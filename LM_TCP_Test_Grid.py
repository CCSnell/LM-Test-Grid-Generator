# LM_TCP_Test_Grid.py
#
# Copyright (C) 2024 Christopher Snell and contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
#
# Additional restriction: Commons Clause
#
# The Commons Clause Restriction is added to the AGPL-3.0 for this software.
#
# **Commons Clause License Condition v1.0**
# The Software is provided under the AGPL-3.0, **with the following added restriction:**
#
# "Sell" means practicing any or all of the rights granted to you under the License to provide to third parties, for a fee or other consideration (including without limitation fees for hosting or consulting/ support services related to the Software), a product or service whose value derives, entirely or substantially, from the functionality of the Software. Any licensee that provides the Software as a service, or offers the Software's functionality as part of a paid service, is deemed to be "selling" the Software.
#
# You may not sell this software.
#
# For details, see: https://commonsclause.com/
#
# If you wish to use this software commercially or obtain a separate license, contact: Christopher Snell

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import struct
import base64
import os
import json
import threading
import socket
import re
import lzma
import ast
import sys


# --- Constants ---
class Config:
    # Path constants
    OLD_TXTVARS_PATH = (
        r"C:\Users\Public\Documents\Temporary_Placeholder\This_Path_Needed_To_Be_Really_Long"
        r"\So_that_the_users_new_Path_Will_hopefully_Be_Shorter_than_This_placeholder"
        r"\because_my_coding_Isnt_That_Great\TextVars.txt"
    )
    SETTINGS_FILE = "test_grid_settings.json"
    PRESETS_FILE = "presets.json"

    # Parameter definitions
    PARAMS = [
        ("Frequency", "10:", 20, 150, "FREQ"),
        ("Mark Speed", "3:", 1000, 3000, "SPEED"),  # Back to original
        ("PWM%", "13:", 40, 100, "PWM%"),
        ("Angle", None, 45, 90, "ANGLE"),
        ("Distance", None, 0.01, 0.04, "DIST")
    ]
    LAYER_COUNT = 25

    # UI Colors and Styling
    COLORS = {
        'bg': '#0f0f0f', 'fg': '#ffffff', 'accent': '#4a9eff', 'accent_hover': '#66b1ff',
        'secondary': '#1a1a1a', 'tertiary': '#252525', 'border': '#303030',
        'success': '#4ade80', 'error': '#f87171', 'text_secondary': '#9ca3af',
        'input_bg': '#1f1f1f', 'input_border': '#2a2a2a', 'input_focus': '#4a9eff'
    }

    # Focal Length Mapping
    FOCAL_LENGTH_MAP = {
        "ZERO": 0, "125": 40, "200": 120, "300": 150,
        "400": 150, "500": 150, "600": 150
    }


# --- Core Utility Functions ---
class Utils:
    @staticmethod
    def get_application_path():
        """Get the directory where the application executable is located"""
        if getattr(sys, 'frozen', False):
            # If the application is run as a bundle, the PyInstaller bootloader
            # extends the sys module by a flag frozen=True and sets the app
            # path into variable _MEIPASS, but we want the executable directory
            return os.path.dirname(sys.executable)
        else:
            # If it's a normal Python script, use the script directory
            return os.path.dirname(os.path.abspath(__file__))

    @staticmethod
    def get_resource_path(relative_path):
        """Get absolute path to resource, works for dev and for PyInstaller"""
        try:
            # PyInstaller creates a temp folder and stores path in _MEIPASS
            base_path = sys._MEIPASS
        except Exception:
            # If not running as PyInstaller bundle, use the script directory
            base_path = os.path.dirname(os.path.abspath(__file__))

        return os.path.join(base_path, relative_path)
        """Get absolute path to resource, works for dev and for PyInstaller"""
        try:
            # PyInstaller creates a temp folder and stores path in _MEIPASS
            base_path = sys._MEIPASS
        except Exception:
            # If not running as PyInstaller bundle, use the script directory
            base_path = os.path.dirname(os.path.abspath(__file__))

        return os.path.join(base_path, relative_path)

    @staticmethod
    def load_templates_from_dat(grid_size):
        dat_filename = f"Test_Grid_{grid_size}.dat"
        dat_path = Utils.get_resource_path(dat_filename)
        try:
            with open(dat_path, 'r') as f:
                content = f.read()
                if content.strip().startswith("template_strings ="):
                    content = content.split('=', 1)[1].strip()
                return ast.literal_eval(content)
        except FileNotFoundError:
            raise FileNotFoundError(
                f"Error: The required template file '{dat_filename}' was not found at '{dat_path}'.")
        except Exception as e:
            raise RuntimeError(f"Error reading or parsing '{dat_filename}': {e}")

    @staticmethod
    def get_emx_bytes(template_name, templates_dict):
        if template_name not in templates_dict:
            raise FileNotFoundError(f"Template '{template_name}' not found in the loaded .dat file.")
        base64_data = templates_dict[template_name]
        compressed_data = base64.b64decode(base64_data)
        decompressed_data = lzma.decompress(compressed_data)
        return bytearray(decompressed_data)

    @staticmethod
    def interp(minval, maxval, steps):
        if steps == 1:
            return [minval]
        delta = (maxval - minval) / (steps - 1)
        return [minval + i * delta for i in range(steps)]

    @staticmethod
    def build_range_str(vals):
        return "  ".join(f"{v:g}" if float(int(v)) != v else str(int(v)) for v in vals)

    @staticmethod
    def patch_textvars_path(buffer, new_path):
        old_bytes = Config.OLD_TXTVARS_PATH.encode('utf-8')
        new_bytes = new_path.encode('utf-8')
        if len(new_bytes) > len(old_bytes):
            raise ValueError("New TextVars.txt path is too long.")
        new_bytes_padded = new_bytes + b' ' * (len(old_bytes) - len(new_bytes))
        return buffer.replace(old_bytes, new_bytes_padded)

    @staticmethod
    def patch_ordered_floats(buffer, target_float, new_values):
        target_bytes = struct.pack('<d', target_float)
        offsets = []
        idx = 0
        while len(offsets) < Config.LAYER_COUNT:
            pos = buffer.find(target_bytes, idx)
            if pos == -1: break
            offsets.append(pos)
            idx = pos + 8
        for off, val in zip(offsets, new_values):
            buffer[off:off + 8] = struct.pack('<d', val)
        return buffer

    @staticmethod
    def patch_field_values(buffer, field_code, new_values):
        # Search for field code at the beginning of a line
        search_pattern = f"\n{field_code}".encode('ascii')
        field_code_length = len(field_code.encode('ascii'))
        offsets = []
        idx = 0

        while len(offsets) < Config.LAYER_COUNT:
            pos = buffer.find(search_pattern, idx)
            if pos == -1: break
            # Store the position after the newline (where field code starts)
            offsets.append(pos + 1)  # +1 to skip the newline
            idx = pos + len(search_pattern)

        # If we didn't find enough with newline prefix, try searching from start of buffer
        if len(offsets) < Config.LAYER_COUNT:
            field_bytes = field_code.encode('ascii')
            if buffer.startswith(field_bytes):
                offsets.insert(0, 0)  # Add position 0 if buffer starts with field code

        for off, val in zip(offsets, new_values):
            # Find the start of the value (after the field code)
            value_start = off + field_code_length

            # Find the end of the line
            line_end = buffer.find(b'\n', value_start)
            if line_end == -1:
                line_end = len(buffer)

            # Calculate the exact length of the original value field
            original_value_length = line_end - value_start

            # Format new value to 6 decimal places
            new_value = f"{val:.6f}"

            # Ensure we maintain the exact same field length
            if len(new_value) < original_value_length:
                # Pad with spaces to maintain exact length
                new_value = new_value.ljust(original_value_length)
            elif len(new_value) > original_value_length:
                # Truncate if too long (shouldn't happen with proper templates)
                new_value = new_value[:original_value_length]

            # Replace exactly the original value area, preserving the newline
            buffer[value_start:line_end] = new_value.encode('ascii')

        return buffer
        field_bytes = field_code.encode('ascii')
        field_code_length = len(field_bytes)
        offsets = []
        idx = 0
        while len(offsets) < Config.LAYER_COUNT:
            pos = buffer.find(field_bytes, idx)
            if pos == -1: break
            offsets.append(pos)
            idx = pos + len(field_bytes)

        print(f"Found {len(offsets)} occurrences of field code '{field_code}'")
        if len(offsets) > 0:
            print(f"First occurrence at offset: {offsets[0]}")

        for i, (off, val) in enumerate(zip(offsets, new_values)):
            if is_integer:
                # Format as integer for mark speed
                vstr = f"{int(val)}".ljust(13)
            else:
                # Format as float for other parameters
                vstr = f"{val:.6f}".ljust(13)

            print(f"Patching offset {off} with value: '{vstr.strip()}'")
            buffer[off + field_code_length:off + field_code_length + 13] = vstr.encode('ascii')
        return buffer

    @staticmethod
    def write_vars_to_txt(x_short, x_range, y_short, y_range, rest_names, rest_vals, txt_path):
        values = [x_short, x_range, y_short, y_range]
        for name, val in zip(rest_names, rest_vals):
            values.extend([name, val])
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(map(str, values)))


# --- Modern UI Widgets ---
class ModernCheckbox(tk.Frame):
    def __init__(self, parent, text="", variable=None, command=None, **kwargs):
        bg = parent.cget('bg')
        super().__init__(parent, bg=bg, **kwargs)
        self.variable = variable or tk.IntVar()
        self.command = command

        # Create checkbox canvas
        self.checkbox = tk.Canvas(self, width=20, height=20, bg=bg, highlightthickness=0)
        self.checkbox.pack(side=tk.LEFT, padx=(0, 8))

        # Create label
        self.label = tk.Label(self, text=text, bg=bg, fg=Config.COLORS['fg'], font=('Segoe UI', 10))
        self.label.pack(side=tk.LEFT)

        self.draw_checkbox()

        # Bind click events
        self.checkbox.bind("<Button-1>", self.toggle)
        self.label.bind("<Button-1>", self.toggle)

    def draw_checkbox(self):
        self.checkbox.delete("all")
        if self.variable.get():
            self.checkbox.create_rectangle(2, 2, 18, 18, fill=Config.COLORS['accent'], outline=Config.COLORS['accent'])
            self.checkbox.create_line(6, 10, 9, 13, 14, 6, fill='white', width=2)
        else:
            self.checkbox.create_rectangle(2, 2, 18, 18, fill=Config.COLORS['input_bg'],
                                           outline=Config.COLORS['input_border'])

    def toggle(self, event=None):
        self.variable.set(1 - self.variable.get())
        self.draw_checkbox()
        if self.command:
            self.command()


class ModernEntry(tk.Entry):
    def __init__(self, parent, **kwargs):
        super().__init__(
            parent,
            bg=Config.COLORS['input_bg'],
            fg=Config.COLORS['fg'],
            insertbackground=Config.COLORS['fg'],
            relief=tk.FLAT,
            bd=0,
            font=('Segoe UI', 10),
            **kwargs
        )

        # Add focus handling
        self.bind('<FocusIn>', self._on_focus_in)
        self.bind('<FocusOut>', self._on_focus_out)

    def _on_focus_in(self, e):
        self.config(
            highlightthickness=1,
            highlightbackground=Config.COLORS['input_focus'],
            highlightcolor=Config.COLORS['input_focus']
        )

    def _on_focus_out(self, e):
        self.config(highlightthickness=0)


class ModernButton(tk.Button):
    def __init__(self, parent, text, command, style='primary', **kwargs):
        padx = kwargs.pop('padx', 20)
        pady = kwargs.pop('pady', 12)

        bg = Config.COLORS['accent'] if style == 'primary' else Config.COLORS['secondary']
        hover = Config.COLORS['accent_hover'] if style == 'primary' else Config.COLORS['tertiary']

        super().__init__(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=Config.COLORS['fg'],
            activebackground=hover,
            activeforeground=Config.COLORS['fg'],
            relief=tk.FLAT,
            bd=0,
            font=('Segoe UI', 12, 'bold'),
            padx=padx,
            pady=pady,
            cursor='hand2',
            **kwargs
        )

        self.original_bg = bg
        self.hover_bg = hover

        # Add hover effects
        self.bind('<Enter>', self._on_enter)
        self.bind('<Leave>', self._on_leave)

    def _on_enter(self, e):
        self.config(bg=self.hover_bg)

    def _on_leave(self, e):
        self.config(bg=self.original_bg)


# --- TCP Server ---
class CommandTCPServer(threading.Thread):
    def __init__(self, app, host='127.0.0.1', port=6223):
        super().__init__(daemon=True)
        self.app = app
        self.host = host
        self.port = port
        self._stop_event = threading.Event()
        self.server_socket = None

    def run(self):
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.host, self.port))
            self.server_socket.listen(5)
            print(f"[TCP Server] Listening on {self.host}:{self.port}")
            self.app.after(0, self.app.set_tcp_status, 'listening')

            while not self._stop_event.is_set():
                self.server_socket.settimeout(1.0)
                try:
                    conn, addr = self.server_socket.accept()
                    threading.Thread(target=self.handle_client, args=(conn, addr), daemon=True).start()
                except socket.timeout:
                    continue
        except Exception as e:
            print(f"[TCP Server] Failed to start: {e}")
            self.app.after(0, self.app.set_tcp_status, 'offline')
        finally:
            if self.server_socket:
                self.server_socket.close()
            print("[TCP Server] Stopped.")
            self.app.after(0, self.app.set_tcp_status, 'offline')

    def handle_client(self, conn, addr):
        with conn:
            try:
                payload = conn.recv(1024).decode("utf-8").strip()
                resp = self.handle_command(payload)
                log_message = f"{payload}: {resp['data']}"
                print(log_message)

                if resp["data"] == "UNKNOWN":
                    self.app.after(0, self.app.set_tcp_status, 'error', message=f"Unknown Var: {payload}")
                else:
                    self.app.after(0, self.app.set_tcp_status, 'complete')

                out = str(resp["data"]) + "\n"
                conn.sendall(out.encode("utf-8"))
            except Exception as e:
                print(f"[TCP Server] Error: {e}")

    def handle_command(self, payload):
        try:
            checked = [i for i, v in enumerate(self.app.check_vars) if v.get()]
            param_shorts = [p[4] for p in Config.PARAMS]
            mins = [mv.get() for mv in self.app.min_vars]
            maxs = [self.app.max_vars[i].get() for i in range(5)]

            def get_axis_vals(idx):
                return Utils.interp(mins[idx], maxs[idx], 5)

            # Handle X row requests
            m = re.match(r"X_R([1-5])", payload)
            if m and len(checked) >= 1:
                idx = checked[0]
                vals = get_axis_vals(idx)
                return {"data": f"{vals[int(m.group(1)) - 1]:g}"}

            # Handle Y row requests
            m = re.match(r"Y_R([1-5])", payload)
            if m and len(checked) >= 2:
                idx = checked[1]
                vals = get_axis_vals(idx)
                return {"data": f"{vals[int(m.group(1)) - 1]:g}"}

            # Handle other variable requests
            if payload.startswith("X_VAR") and len(checked) >= 1:
                return {"data": param_shorts[checked[0]]}
            if payload.startswith("Y_VAR") and len(checked) >= 2:
                return {"data": param_shorts[checked[1]]}
            if payload.startswith("X_RANGE") and len(checked) >= 1:
                return {"data": "  ".join(f"{v:g}" for v in get_axis_vals(checked[0]))}
            if payload.startswith("Y_RANGE") and len(checked) >= 2:
                return {"data": "  ".join(f"{v:g}" for v in get_axis_vals(checked[1]))}

            # Handle rest parameters
            rest = [i for i in range(5) if i not in checked]
            while len(rest) < 3:
                rest.append(None)

            if payload.startswith("VAR_3N"):
                idx = rest[0]
                return {"data": param_shorts[idx] if idx is not None else ""}
            if payload.startswith("VAL3"):
                idx = rest[0]
                return {"data": f"{mins[idx]:g}" if idx is not None else ""}
            if payload.startswith("VAR_4N"):
                idx = rest[1]
                return {"data": param_shorts[idx] if idx is not None else ""}
            if payload.startswith("VAL4"):
                idx = rest[1]
                return {"data": f"{mins[idx]:g}" if idx is not None else ""}
            if payload.startswith("VAR_5N"):
                idx = rest[2]
                return {"data": param_shorts[idx] if idx is not None else ""}
            if payload.startswith("VAL5"):
                idx = rest[2]
                return {"data": f"{mins[idx]:g}" if idx is not None else ""}

            return {"data": "UNKNOWN"}
        except Exception as e:
            return {"data": f"ERROR: {e}"}

    def stop(self):
        self._stop_event.set()
        if self.server_socket:
            try:
                # Send connection to wake up accept()
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.connect((self.host, self.port))
            except Exception:
                pass


# --- Main Application ---
class GridApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Test Grid Generator")
        self.configure(bg=Config.COLORS['bg'])
        self.tcp_blinker_id = None
        self.presets = {}
        self.settings = {}

        # Initialize app
        self.load_settings()
        self.create_ui()
        self.load_presets()
        self.update_ui_states()
        self.update_idletasks()

        # Set initial size
        req_width = self.winfo_reqwidth() + 40
        req_height = self.winfo_reqheight() + 40
        width = self.settings.get('window_width', req_width)
        height = self.settings.get('window_height', req_height)
        self.geometry(f"{width}x{height}")
        self.minsize(req_width, req_height)

    def create_ui(self):
        """Create the main UI components"""
        self.create_root_container()
        self.create_top_frame()
        self.create_instructions_frame()
        self.create_content_frame()
        self.create_presets_ui()

    def create_root_container(self):
        """Create the scrollable root container"""
        root_container = tk.Frame(self, bg=Config.COLORS['bg'])
        root_container.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(root_container, bg=Config.COLORS['bg'], highlightthickness=0)
        scrollbar = ttk.Scrollbar(root_container, orient="vertical", command=canvas.yview)

        self.scrollable_frame = tk.Frame(canvas, bg=Config.COLORS['bg'])
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def create_top_frame(self):
        """Create the top frame with title and status indicators"""
        top_frame = tk.Frame(self.scrollable_frame, bg=Config.COLORS['bg'])
        top_frame.pack(fill=tk.X, padx=10, pady=10)

        # Title
        tk.Label(
            top_frame,
            text="Test Grid Generator",
            font=('Segoe UI', 24, 'bold'),
            bg=Config.COLORS['bg'],
            fg=Config.COLORS['fg']
        ).pack(side=tk.LEFT)

        # Status indicators
        status_frame = tk.Frame(top_frame, bg=Config.COLORS['bg'])
        status_frame.pack(side=tk.RIGHT)

        self.tcp_status_label = tk.Label(
            status_frame,
            text="TCP Server Offline",
            font=('Segoe UI', 10),
            bg=Config.COLORS['bg'],
            fg=Config.COLORS['text_secondary']
        )
        self.tcp_status_label.pack(side=tk.LEFT, padx=(0, 5))

        self.tcp_status_indicator = tk.Canvas(
            status_frame,
            width=15,
            height=15,
            bg=Config.COLORS['bg'],
            highlightthickness=0
        )
        self.tcp_status_indicator.pack(side=tk.LEFT)

        self.set_tcp_status('offline')

    def create_instructions_frame(self):
        """Create the instructions panel"""
        instructions_frame = tk.Frame(
            self.scrollable_frame,
            bg=Config.COLORS['secondary'],
            highlightbackground=Config.COLORS['border'],
            highlightthickness=1
        )
        instructions_frame.pack(fill=tk.X, pady=(0, 15), padx=10)

        instructions_inner = tk.Frame(instructions_frame, bg=Config.COLORS['secondary'])
        instructions_inner.pack(padx=25, pady=20, fill=tk.X)

        instructions = [
            ("THIS WILL ONLY WORK IN LENMARK WITH TEXT 'AUTOMATIZATION'(v2023.3.03+).", 'bold', 'center'),
            ("THIS IS CURRENTLY ONLY WORKING/TESTED WITH FEELTEK FR-10U AND UV LASER", 'bold', 'center'),
            "1. Select Grid Size, Focal Length, and other options.",
            "2. Choose exactly two parameters to vary on the X and Y axes.",
            "3. Set the min/max values for your selected parameters.",
            "4. Click 'Generate EMX Grid' and choose where to save the file.",
            "5. All variables will AUTOMATICALLY update BEFORE marking and show in LenMark after.",
            ("!! LEAVE THIS WINDOW OPEN BEFORE CLICKING 'MARK' IN LENMARK !!", 'bold', 'center')
        ]

        for item in instructions:
            if isinstance(item, tuple):
                text, weight, justification = item
                label = tk.Label(
                    instructions_inner,
                    text=text,
                    font=('Segoe UI', 10, weight),
                    bg=Config.COLORS['secondary'],
                    fg=Config.COLORS['text_secondary'],
                    justify=justification
                )
                label.pack(fill='x')  # Fill to allow centering
            else:
                label = tk.Label(
                    instructions_inner,
                    text=item,
                    font=('Segoe UI', 10),
                    bg=Config.COLORS['secondary'],
                    fg=Config.COLORS['text_secondary'],
                    justify='left'
                )
                label.pack(anchor='w')

    def create_content_frame(self):
        """Create the main content area with options and parameters"""
        content_frame = tk.Frame(self.scrollable_frame, bg=Config.COLORS['bg'])
        content_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        self.create_options_frame(content_frame)
        self.create_parameters_frame(content_frame)

    def create_options_frame(self, parent):
        """Create the options panel"""
        options_frame = tk.Frame(
            parent,
            bg=Config.COLORS['secondary'],
            padx=20,
            pady=20,
            highlightbackground=Config.COLORS['border'],
            highlightthickness=1
        )
        options_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

        # Options header
        tk.Label(
            options_frame,
            text="Options",
            font=('Segoe UI', 14, 'bold'),
            bg=Config.COLORS['secondary'],
            fg=Config.COLORS['fg']
        ).pack(anchor='w', pady=(0, 15))

        # Grid size selector
        tk.Label(
            options_frame,
            text="Grid Size:",
            bg=Config.COLORS['secondary'],
            fg=Config.COLORS['fg']
        ).pack(anchor='w')

        self.grid_size_var = tk.StringVar(value="15mm")
        ttk.Combobox(
            options_frame,
            textvariable=self.grid_size_var,
            values=["5mm", "10mm", "15mm"],
            state="readonly",
            width=20
        ).pack(anchor='w', pady=(0, 10))

        # Focal length selector
        tk.Label(
            options_frame,
            text="Focal Length:",
            bg=Config.COLORS['secondary'],
            fg=Config.COLORS['fg']
        ).pack(anchor='w')

        self.focal_length_var = tk.StringVar(value="125")
        ttk.Combobox(
            options_frame,
            textvariable=self.focal_length_var,
            values=list(Config.FOCAL_LENGTH_MAP.keys()),
            state="readonly",
            width=20
        ).pack(anchor='w', pady=(0, 10))

        # Hatch settings
        hatch_frame = tk.Frame(options_frame, bg=Config.COLORS['secondary'])
        hatch_frame.pack(fill=tk.X, pady=5)

        self.hatch_var = tk.IntVar(value=1)
        ModernCheckbox(
            hatch_frame,
            text="2 Pass Hatch Angle",
            variable=self.hatch_var,
            command=self.toggle_angle_entry
        ).pack(side=tk.LEFT)

        self.angle_var = tk.DoubleVar(value=138.65)
        self.angle_entry = ModernEntry(hatch_frame, textvariable=self.angle_var, width=8)
        self.angle_entry.pack(side=tk.LEFT, padx=5)

        # Other options
        self.long_filename_var = tk.IntVar(value=1)
        ModernCheckbox(
            options_frame,
            text="Use Long Filenames",
            variable=self.long_filename_var
        ).pack(anchor='w', pady=5)

        self.open_after_generate_var = tk.IntVar(value=0)
        ModernCheckbox(
            options_frame,
            text="Open File After Generation",
            variable=self.open_after_generate_var
        ).pack(anchor='w', pady=5)

    def create_parameters_frame(self, parent):
        """Create the parameters panel"""
        params_frame = tk.Frame(
            parent,
            bg=Config.COLORS['secondary'],
            padx=20,
            pady=20,
            highlightbackground=Config.COLORS['border'],
            highlightthickness=1
        )
        params_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Parameters header
        tk.Label(
            params_frame,
            text="Parameters",
            font=('Segoe UI', 14, 'bold'),
            bg=Config.COLORS['secondary'],
            fg=Config.COLORS['fg']
        ).grid(row=0, column=0, columnspan=3, sticky='w', pady=(0, 15))

        # Parameter controls
        self.check_vars, self.min_vars, self.max_vars, self.max_widgets = [], [], [], []
        self.checkbox_widgets = []

        for i, (label, *_) in enumerate(Config.PARAMS):
            var = tk.IntVar()
            cb = ModernCheckbox(params_frame, text=label, variable=var, command=self.update_ui_states)
            cb.grid(row=i + 1, column=0, sticky='w', pady=2)
            self.check_vars.append(var)
            self.checkbox_widgets.append(cb)

            min_var = tk.DoubleVar(value=Config.PARAMS[i][2])
            max_var = tk.DoubleVar(value=Config.PARAMS[i][3])
            self.min_vars.append(min_var)
            self.max_vars.append(max_var)

            tk.Entry(params_frame, textvariable=min_var, width=10).grid(row=i + 1, column=1, padx=5)
            max_entry = tk.Entry(params_frame, textvariable=max_var, width=10)
            max_entry.grid(row=i + 1, column=2, padx=5)
            self.max_widgets.append(max_entry)

        params_frame.grid_rowconfigure(len(Config.PARAMS) + 1, weight=1)

        # Bottom controls
        bottom_frame = tk.Frame(params_frame, bg=Config.COLORS['secondary'])
        bottom_frame.grid(row=len(Config.PARAMS) + 2, column=0, columnspan=3, sticky='sew', pady=(15, 0))
        bottom_frame.grid_columnconfigure(0, weight=1)
        bottom_frame.grid_columnconfigure(1, weight=0)

        self.status_label = tk.Label(
            bottom_frame,
            text="Ready",
            font=('Segoe UI', 10),
            bg=Config.COLORS['secondary'],
            fg=Config.COLORS['text_secondary'],
            wraplength=300,  # Wrap text at 300 pixels
            justify='left',
            anchor='w'
        )
        self.status_label.grid(row=0, column=0, sticky='w', padx=(0, 10))

        ModernButton(bottom_frame, text="Generate EMX Grid", command=self.run_patch).grid(row=0, column=1, sticky='e')

    def create_presets_ui(self):
        """Create the presets management UI"""
        presets_container = tk.Frame(
            self.scrollable_frame,
            bg=Config.COLORS['secondary'],
            highlightbackground=Config.COLORS['border'],
            highlightthickness=1
        )
        presets_container.pack(fill=tk.X, padx=10, pady=(0, 10))

        # Presets top bar
        top_bar = tk.Frame(presets_container, bg=Config.COLORS['secondary'])
        top_bar.pack(fill=tk.X, padx=10, pady=10)

        tk.Label(
            top_bar,
            text="Presets:",
            font=('Segoe UI', 11, 'bold'),
            bg=Config.COLORS['secondary'],
            fg=Config.COLORS['fg']
        ).pack(side=tk.LEFT)

        # Presets dropdown
        self.preset_var = tk.StringVar()
        self.preset_dropdown = ttk.Combobox(top_bar, textvariable=self.preset_var, state="readonly")
        self.preset_dropdown.pack(side=tk.LEFT, padx=10, fill=tk.X, expand=True)
        self.preset_dropdown.bind("<<ComboboxSelected>>", self.load_preset)

        # Toggle control button
        self.preset_controls_var = tk.IntVar(value=0)
        plus_button = ModernButton(
            top_bar,
            text="+",
            command=self.toggle_preset_controls,
            style='secondary',
            padx=10,
            pady=5
        )
        plus_button.pack(side=tk.LEFT)

        # Preset management controls (initially hidden)
        self.preset_management_frame = tk.Frame(presets_container, bg=Config.COLORS['secondary'])

        controls_inner = tk.Frame(self.preset_management_frame, bg=Config.COLORS['secondary'])
        controls_inner.pack(fill=tk.X, padx=10, pady=(0, 10))

        # Preset name entry
        self.preset_name_var = tk.StringVar()
        self.preset_name_entry = ModernEntry(controls_inner, textvariable=self.preset_name_var)
        self.preset_name_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Preset action buttons
        save_button = ModernButton(
            controls_inner,
            text="Save",
            command=self.save_preset,
            style='secondary',
            padx=10,
            pady=5
        )
        save_button.pack(side=tk.LEFT, padx=(10, 0))

        delete_button = ModernButton(
            controls_inner,
            text="Delete",
            command=self.delete_preset,
            style='secondary',
            padx=10,
            pady=5
        )
        delete_button.pack(side=tk.LEFT, padx=(5, 0))

        import_button = ModernButton(
            controls_inner,
            text="Import",
            command=self.import_presets,
            style='secondary',
            padx=10,
            pady=5
        )
        import_button.pack(side=tk.LEFT, padx=(5, 0))

        export_button = ModernButton(
            controls_inner,
            text="Export",
            command=self.export_presets,
            style='secondary',
            padx=10,
            pady=5
        )
        export_button.pack(side=tk.LEFT, padx=(5, 0))

    def set_tcp_status(self, status, message=None):
        """Update TCP status indicator"""
        self.stop_blinking()
        status_map = {
            'offline': ("TCP Server Offline", Config.COLORS['error']),
            'listening': ("TCP Server Listening", Config.COLORS['success']),
            'ready': ("TCP Server Ready", Config.COLORS['success']),
            'complete': ("Transmission Complete", Config.COLORS['success']),
            'error': ("Error", Config.COLORS['error'])
        }
        text, color = status_map.get(status, ("Unknown State", Config.COLORS['text_secondary']))

        if message:
            text = message

        self.tcp_status_label.config(text=text, fg=color)
        self.tcp_status_indicator.delete("all")
        self.tcp_status_indicator.create_oval(2, 2, 13, 13, fill=color, outline=color)

        if status in ['ready', 'error']:
            self.start_blinking(color)

    def start_blinking(self, color):
        """Start blinking the status indicator"""
        self.stop_blinking()
        self.blink_state = True
        self.blink_color = color
        self._blink()

    def stop_blinking(self):
        """Stop blinking the status indicator"""
        if self.tcp_blinker_id:
            self.after_cancel(self.tcp_blinker_id)
            self.tcp_blinker_id = None

    def _blink(self):
        """Blink animation for the status indicator"""
        color = self.blink_color if self.blink_state else Config.COLORS['bg']

        self.tcp_status_indicator.delete("all")
        self.tcp_status_indicator.create_oval(2, 2, 13, 13, fill=color, outline=color)

        self.blink_state = not self.blink_state
        self.tcp_blinker_id = self.after(500, self._blink)

    def toggle_angle_entry(self):
        """Enable/disable angle entry based on hatch checkbox"""
        state = 'normal' if self.hatch_var.get() else 'disabled'
        self.angle_entry.config(state=state)

    def update_ui_states(self):
        """Update UI states based on selections"""
        checked_count = sum(v.get() for v in self.check_vars)

        if checked_count > 2:
            self.status_label.config(text="Error: Select a maximum of two parameters.", fg=Config.COLORS['error'])
        elif checked_count < 2:
            self.status_label.config(text="Select two parameters for the grid.", fg=Config.COLORS['text_secondary'])
        else:
            self.status_label.config(text="Ready to generate.", fg=Config.COLORS['success'])

        # Enable/disable max value entries
        for i, widget in enumerate(self.max_widgets):
            widget.config(state='normal' if self.check_vars[i].get() else 'disabled')

    def run_patch(self):
        """Generate the EMX grid file"""
        # Check that exactly two parameters are selected
        checked_indices = [i for i, v in enumerate(self.check_vars) if v.get()]
        if len(checked_indices) != 2:
            messagebox.showerror("Selection Error", "Please select exactly two parameters.")
            return

        try:
            # Load templates
            grid_size = self.grid_size_var.get()
            templates_dict = Utils.load_templates_from_dat(grid_size)
            self.status_label.config(text=f"Loaded {grid_size} templates...", fg=Config.COLORS['text_secondary'])

            # Get template name
            hatch_count = "2Hatch" if self.hatch_var.get() else "1Hatch"
            focal_key = self.focal_length_var.get()
            focal_val = Config.FOCAL_LENGTH_MAP[focal_key]
            template_name = f"Test_Grid_TCP_{grid_size}_{hatch_count}_Z{focal_val}.emx"

            # Get template bytes
            buffer = Utils.get_emx_bytes(template_name, templates_dict)
            self.status_label.config(text=f"Processing: {template_name}", fg=Config.COLORS['text_secondary'])

            # Calculate parameter values
            x_idx, y_idx = checked_indices
            x_vals = Utils.interp(self.min_vars[x_idx].get(), self.max_vars[x_idx].get(), 5)
            y_vals = Utils.interp(self.min_vars[y_idx].get(), self.max_vars[y_idx].get(), 5)

            default_filename = self.get_default_filename(checked_indices, x_vals, y_vals)

            # Generate all parameter values for the grid
            all_vals = {p[4]: [] for p in Config.PARAMS}
            for j in range(5):
                for i in range(5):
                    row = [v.get() for v in self.min_vars]
                    row[x_idx] = x_vals[i]
                    row[y_idx] = y_vals[j]
                    for k, p in enumerate(Config.PARAMS):
                        all_vals[p[4]].append(row[k])

            # Patch the template with parameter values
            buffer = Utils.patch_ordered_floats(buffer, 22.2, all_vals["ANGLE"])
            buffer = Utils.patch_ordered_floats(buffer, 0.1919, all_vals["DIST"])
            buffer = Utils.patch_field_values(buffer, "10:", all_vals["FREQ"])
            buffer = Utils.patch_field_values(buffer, "3:", all_vals["SPEED"])
            buffer = Utils.patch_field_values(buffer, "13:", all_vals["PWM%"])

            # Create TextVars.txt
            app_dir = Utils.get_application_path()
            textvars_path = os.path.join(app_dir, "TextVars.txt")
            buffer = Utils.patch_textvars_path(buffer, textvars_path)

            # Write parameter values to TextVars.txt
            rest_indices = [i for i in range(len(Config.PARAMS)) if i not in checked_indices]
            rest_names = [Config.PARAMS[i][4] for i in rest_indices]
            rest_vals = [f"{self.min_vars[i].get():g}" for i in rest_indices]

            Utils.write_vars_to_txt(
                Config.PARAMS[x_idx][4], Utils.build_range_str(x_vals),
                Config.PARAMS[y_idx][4], Utils.build_range_str(y_vals),
                rest_names, rest_vals, textvars_path
            )

            # Save the EMX file
            out_path = filedialog.asksaveasfilename(
                defaultextension=".emx",
                filetypes=[("EMX Files", "*.emx")],
                initialfile=default_filename
            )

            if out_path:
                with open(out_path, 'wb') as f:
                    f.write(buffer)
                self.status_label.config(
                    text=f"Successfully generated {os.path.basename(out_path)}",
                    fg=Config.COLORS['success']
                )
                self.set_tcp_status('ready')

                # Open file if requested
                if self.open_after_generate_var.get():
                    try:
                        os.startfile(out_path)
                    except AttributeError:
                        print(f"Cannot auto-open file. Find it at: {out_path}")

                self.save_settings()

        except Exception as e:
            messagebox.showerror("Error", f"An error occurred: {e}")
            self.status_label.config(text="Generation failed.", fg=Config.COLORS['error'])

    def get_default_filename(self, checked_indices, x_vals, y_vals):
        """Generate default filename based on selected parameters"""
        param_shorts = [p[4] for p in Config.PARAMS]
        x_idx, y_idx = checked_indices

        if self.long_filename_var.get():
            parts = []
            for i, p in enumerate(Config.PARAMS):
                short_name = p[4]
                if i == x_idx:
                    val_str = f"{x_vals[0]:g}-{x_vals[-1]:g}"
                elif i == y_idx:
                    val_str = f"{y_vals[0]:g}-{y_vals[-1]:g}"
                else:
                    val_str = f"{self.min_vars[i].get():g}"
                parts.append(f"{short_name}{val_str}")
            return f"Test_Grid_{'_'.join(parts)}.emx"
        else:
            return f"Test_Grid_{param_shorts[x_idx]}_vs_{param_shorts[y_idx]}.emx"

    def save_settings(self):
        """Save current settings to file"""
        self.settings['grid_size'] = self.grid_size_var.get()
        self.settings['focal_length'] = self.focal_length_var.get()
        self.settings['hatch'] = self.hatch_var.get()
        self.settings['checks'] = [v.get() for v in self.check_vars]
        self.settings['mins'] = [v.get() for v in self.min_vars]
        self.settings['maxs'] = [v.get() for v in self.max_vars]
        self.settings['long_filename'] = self.long_filename_var.get()
        self.settings['open_after'] = self.open_after_generate_var.get()
        self.settings['window_width'] = self.winfo_width()
        self.settings['window_height'] = self.winfo_height()

        with open(Config.SETTINGS_FILE, 'w') as f:
            json.dump(self.settings, f, indent=4)

    def load_settings(self):
        """Load settings from file"""
        if not os.path.exists(Config.SETTINGS_FILE):
            return

        try:
            with open(Config.SETTINGS_FILE, 'r') as f:
                self.settings = json.load(f)
        except (json.JSONDecodeError, TypeError):
            print("Could not load settings, file might be corrupt.")
            self.settings = {}

    def apply_loaded_settings(self):
        """Apply loaded settings to UI elements"""
        self.grid_size_var.set(self.settings.get('grid_size', '15mm'))
        self.focal_length_var.set(self.settings.get('focal_length', '125'))
        self.hatch_var.set(self.settings.get('hatch', 1))
        self.long_filename_var.set(self.settings.get('long_filename', 1))
        self.open_after_generate_var.set(self.settings.get('open_after', 0))

        # Apply checkbox settings
        for i, v in enumerate(self.settings.get('checks', [])):
            if i < len(self.check_vars):
                self.check_vars[i].set(v)
                self.checkbox_widgets[i].draw_checkbox()

        # Apply min/max values
        for i, v in enumerate(self.settings.get('mins', [])):
            if i < len(self.min_vars):
                self.min_vars[i].set(v)

        for i, v in enumerate(self.settings.get('maxs', [])):
            if i < len(self.max_widgets):
                self.max_vars[i].set(v)

    def load_presets(self):
        """Load presets from file"""
        if os.path.exists(Config.PRESETS_FILE):
            try:
                with open(Config.PRESETS_FILE, 'r') as f:
                    self.presets = json.load(f)
            except (json.JSONDecodeError, TypeError):
                self.presets = {}
        else:
            self.presets = {}

        self._update_presets_dropdown()
        self.apply_loaded_settings()  # Apply last used settings

    def _update_presets_dropdown(self):
        """Update presets dropdown values"""
        preset_names = ["Default"] + sorted(list(self.presets.keys()))
        self.preset_dropdown['values'] = preset_names
        self.preset_var.set("Default")

    def toggle_preset_controls(self):
        """Show/hide preset management controls"""
        if self.preset_management_frame.winfo_ismapped():
            self.preset_management_frame.pack_forget()
        else:
            self.preset_management_frame.pack(fill=tk.X, expand=True)

    def save_preset(self):
        """Save current settings as a preset"""
        name = self.preset_name_var.get().strip()
        if not name:
            messagebox.showwarning("Input Required", "Please enter a name for the preset.")
            return

        if name == "Default":
            messagebox.showerror("Invalid Name", "'Default' is a reserved name and cannot be used.")
            return

        if name in self.presets:
            if not messagebox.askyesno("Confirm Overwrite",
                                       f"A preset named '{name}' already exists. Do you want to overwrite it?"):
                return

        # Collect preset data
        preset_data = {
            'grid_size': self.grid_size_var.get(),
            'focal_length': self.focal_length_var.get(),
            'hatch': self.hatch_var.get(),
            'angle': self.angle_var.get(),
            'long_filename': self.long_filename_var.get(),
            'open_after': self.open_after_generate_var.get(),
            'checks': [v.get() for v in self.check_vars],
            'mins': [v.get() for v in self.min_vars],
            'maxs': [v.get() for v in self.max_vars]
        }

        # Save the preset
        self.presets[name] = preset_data

        try:
            with open(Config.PRESETS_FILE, 'w') as f:
                json.dump(self.presets, f, indent=4)
            self.status_label.config(text=f"Preset '{name}' saved.", fg=Config.COLORS['success'])
        except Exception as e:
            messagebox.showerror("Error", f"Could not save presets file: {e}")

        self._update_presets_dropdown()
        self.preset_var.set(name)

    def delete_preset(self):
        """Delete selected preset"""
        name = self.preset_var.get()
        if not name or name == "Default":
            messagebox.showwarning("Invalid Selection", "Please select a valid preset to delete.")
            return

        if messagebox.askyesno("Confirm Deletion", f"Are you sure you want to delete the preset '{name}'?"):
            if name in self.presets:
                del self.presets[name]
                try:
                    with open(Config.PRESETS_FILE, 'w') as f:
                        json.dump(self.presets, f, indent=4)
                    self.status_label.config(text=f"Preset '{name}' deleted.", fg=Config.COLORS['success'])
                except Exception as e:
                    messagebox.showerror("Error", f"Could not save presets file: {e}")

                self._update_presets_dropdown()

    def load_preset(self, event=None):
        """Load selected preset"""
        name = self.preset_var.get()
        if name == "Default":
            self.apply_loaded_settings()  # Reload last used settings for default
            self.status_label.config(text="Loaded last used settings.", fg=Config.COLORS['success'])
            return

        if name not in self.presets:
            return

        preset_data = self.presets[name]

        # Apply preset values to UI
        self.grid_size_var.set(preset_data.get('grid_size', '15mm'))
        self.focal_length_var.set(preset_data.get('focal_length', '125'))
        self.hatch_var.set(preset_data.get('hatch', 1))
        self.angle_var.set(preset_data.get('angle', 138.65))
        self.long_filename_var.set(preset_data.get('long_filename', 1))
        self.open_after_generate_var.set(preset_data.get('open_after', 0))

        # Apply parameter settings
        for i, v in enumerate(preset_data.get('checks', [])):
            if i < len(self.check_vars):
                self.check_vars[i].set(v)
                self.checkbox_widgets[i].draw_checkbox()

        for i, v in enumerate(preset_data.get('mins', [])):
            if i < len(self.min_vars):
                self.min_vars[i].set(v)

        for i, v in enumerate(preset_data.get('maxs', [])):
            if i < len(self.max_vars):
                self.max_vars[i].set(v)

        self.update_ui_states()
        self.status_label.config(text=f"Loaded preset: {name}", fg=Config.COLORS['success'])

    def import_presets(self):
        """Import presets from a file"""
        filepath = filedialog.askopenfilename(
            title="Import Presets",
            filetypes=[("JSON files", "*.json")],
            defaultextension=".json"
        )
        if not filepath:
            return

        try:
            with open(filepath, 'r') as f:
                new_presets = json.load(f)

            self.presets.update(new_presets)

            with open(Config.PRESETS_FILE, 'w') as f:
                json.dump(self.presets, f, indent=4)

            self._update_presets_dropdown()
            self.status_label.config(text="Presets imported successfully.", fg=Config.COLORS['success'])

        except Exception as e:
            messagebox.showerror("Import Error", f"Failed to import presets: {e}")

    def export_presets(self):
        """Export presets to a file"""
        filepath = filedialog.asksaveasfilename(
            title="Export Presets",
            filetypes=[("JSON files", "*.json")],
            defaultextension=".json",
            initialfile="presets.json"
        )
        if not filepath:
            return

        try:
            with open(filepath, 'w') as f:
                json.dump(self.presets, f, indent=4)
            self.status_label.config(text="Presets exported successfully.", fg=Config.COLORS['success'])
        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to export presets: {e}")


# --- Application Entry Point ---
if __name__ == "__main__":
    app = GridApp()
    tcp_server = CommandTCPServer(app)
    tcp_server.start()


    def on_closing():
        app.save_settings()
        tcp_server.stop()
        app.destroy()


    app.protocol("WM_DELETE_WINDOW", on_closing)
    app.mainloop()
