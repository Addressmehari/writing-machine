import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk, ImageFilter
import subprocess
from svgpathtools import svg2paths
from shapely.geometry import Polygon, LineString
from shapely.ops import unary_union
import os
import re
import threading
import tempfile


class ImageToGcodeApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Image to G-code Converter")
        self.root.geometry("800x600")  # Increased size for preview
        
        # Variables
        self.input_path = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.output_filename = tk.StringVar(value="output")
        self.threshold = tk.IntVar(value=128)
        self.scale = tk.DoubleVar(value=1.0)
        self.feed_rate = tk.IntVar(value=100)
        
        # Preview variables
        self.original_image = None
        self.preview_image = None
        self.preview_label = None
        self.preview_update_id = None
        
        # Create UI
        self.create_widgets()
        
        # Bind threshold changes to preview update
        self.threshold.trace_add('write', self.schedule_preview_update)
    
    def create_widgets(self):
        # Main frame
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Left frame for controls
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        
        # Right frame for preview
        preview_frame = ttk.LabelFrame(main_frame, text="Live Preview")
        preview_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        # Input File Selection
        ttk.Label(control_frame, text="Input Image:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        ttk.Entry(control_frame, textvariable=self.input_path, width=30).grid(row=0, column=1, padx=5, pady=5)
        ttk.Button(control_frame, text="Browse...", command=self.browse_input).grid(row=0, column=2, padx=5, pady=5)
        
        # Output Directory Selection
        ttk.Label(control_frame, text="Output Directory:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        ttk.Entry(control_frame, textvariable=self.output_dir, width=30).grid(row=1, column=1, padx=5, pady=5)
        ttk.Button(control_frame, text="Browse...", command=self.browse_output_dir).grid(row=1, column=2, padx=5, pady=5)
        
        # Output Filename
        ttk.Label(control_frame, text="Output Filename:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        ttk.Entry(control_frame, textvariable=self.output_filename, width=30).grid(row=2, column=1, columnspan=2, padx=5, pady=5, sticky="w")
        
        # Parameters
        ttk.Label(control_frame, text="Threshold (0-255):").grid(row=3, column=0, padx=5, pady=5, sticky="w")
        threshold_frame = ttk.Frame(control_frame)
        threshold_frame.grid(row=3, column=1, columnspan=2, padx=5, pady=5, sticky="ew")
        ttk.Scale(threshold_frame, from_=0, to=255, variable=self.threshold, orient=tk.HORIZONTAL, 
                 command=lambda x: self.update_threshold_label()).pack(side=tk.TOP, fill=tk.X)
        self.threshold_label = ttk.Label(threshold_frame, text="128")
        self.threshold_label.pack(side=tk.TOP)
        
        ttk.Label(control_frame, text="Scale:").grid(row=4, column=0, padx=5, pady=5, sticky="w")
        ttk.Spinbox(control_frame, from_=0.01, to=10.0, increment=0.1, textvariable=self.scale, width=10).grid(row=4, column=1, padx=5, pady=5, sticky="w")
        
        ttk.Label(control_frame, text="Feed Rate:").grid(row=5, column=0, padx=5, pady=5, sticky="w")
        ttk.Spinbox(control_frame, from_=100, to=5000, increment=100, textvariable=self.feed_rate, width=10).grid(row=5, column=1, padx=5, pady=5, sticky="w")
        
        # Convert Button
        ttk.Button(control_frame, text="Convert to G-code", command=self.convert).grid(row=6, column=0, columnspan=3, pady=20, sticky="ew")
        
        # Preview area
        self.preview_label = ttk.Label(preview_frame, text="No image loaded", background="white")
        self.preview_label.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Status Bar
        self.status_var = tk.StringVar()
        self.status_var.set("Ready")
        ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W).pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=5)
    
    def update_threshold_label(self):
        self.threshold_label.config(text=str(self.threshold.get()))
    
    def browse_input(self):
        filetypes = (
            ('Image files', '*.jpg *.jpeg *.png *.bmp *.gif'),
            ('All files', '*.*')
        )
        filename = filedialog.askopenfilename(title="Select an image file", filetypes=filetypes)
        if filename:
            self.input_path.set(filename)
            if not self.output_filename.get() or self.output_filename.get() == "output":
                self.output_filename.set(os.path.splitext(os.path.basename(filename))[0])
            
            # Load image for preview
            self.load_image_for_preview(filename)
            # Generate initial preview
            self.update_preview()
    
    def load_image_for_preview(self, filename):
        try:
            self.original_image = Image.open(filename).convert('L')
            self.preview_label.config(text="Generating preview...")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load image: {str(e)}")
    
    def schedule_preview_update(self, *args):
        """Schedule preview update to avoid too frequent updates"""
        if self.preview_update_id:
            self.root.after_cancel(self.preview_update_id)
        
        self.preview_update_id = self.root.after(300, self.update_preview)  # 300ms delay
    
    def update_preview(self):
        """Update the live preview with current threshold"""
        if not self.original_image:
            return
        
        # Run in thread to avoid GUI freezing
        thread = threading.Thread(target=self._generate_preview)
        thread.daemon = True
        thread.start()
    
    def _generate_preview(self):
        """Generate preview image in background thread"""
        try:
            # Apply the same edge detection as in conversion
            edges = self.original_image.filter(ImageFilter.FIND_EDGES)
            bw_edges = edges.point(lambda x: 0 if x > self.threshold.get() else 255, '1')
            
            # Convert to RGB for display (black and white)
            preview_img = bw_edges.convert('RGB')
            
            # Resize for display while maintaining aspect ratio
            display_size = (400, 400)
            preview_img.thumbnail(display_size, Image.Resampling.LANCZOS)
            
            # Convert to PhotoImage for tkinter
            photo = ImageTk.PhotoImage(preview_img)
            
            # Update GUI in main thread
            self.root.after(0, self._update_preview_gui, photo)
            
        except Exception as e:
            self.root.after(0, lambda: self.preview_label.config(text=f"Preview error: {str(e)}"))
    
    def _update_preview_gui(self, photo_image):
        """Update the preview image in the main thread"""
        self.preview_image = photo_image  # Keep reference
        self.preview_label.config(image=self.preview_image, text="")
    
    def browse_output_dir(self):
        directory = filedialog.askdirectory(title="Select output directory")
        if directory:
            self.output_dir.set(directory)
    
    def image_to_svg_outline(self, input_path, output_path, threshold=128):
        try:
            img = Image.open(input_path).convert('L')
            edges = img.filter(ImageFilter.FIND_EDGES)
            bw_edges = edges.point(lambda x: 0 if x > threshold else 255, '1')
            pbm_path = os.path.join(os.path.dirname(output_path), "temp_edges.pbm")
            bw_edges.save(pbm_path)
            
            # Ensure potrace is in your PATH or set the full path here
            potrace_path = "potrace" 
            # If on Windows and using a specific path, uncomment and update:
            # potrace_path = r"C:\path\to\potrace.exe"
            
            subprocess.run([potrace_path, pbm_path, "-s", "-o", output_path], check=True)
            os.remove(pbm_path)  # Clean up temporary file
            return True
        except Exception as e:
            messagebox.showerror("Error", f"Failed to convert image to SVG: {str(e)}")
            return False
    
    def svg_to_gcode(self, svg_file, gcode_file, scale=0.5, feed_rate=800):
        try:
            PEN_UP_Z = 1
            PEN_DOWN_Z = 0
            SIMPLIFY_TOL = 1.0
            
            def path_to_coords(path, num_samples=200):
                points = [path.point(t) for t in [i/num_samples for i in range(num_samples+1)]]
                return [(p.real * scale, p.imag * scale) for p in points]
            
            paths, _ = svg2paths(svg_file)
            polygons = []
            
            for path in paths:
                coords = path_to_coords(path, num_samples=400)
                if len(coords) > 3:
                    poly = Polygon(coords)
                    if poly.is_valid and poly.area > 5:
                        polygons.append(poly)
            
            if not polygons:
                messagebox.showerror("Error", "No valid paths found in the SVG.")
                return False
            
            merged = unary_union(polygons)
            
            with open(gcode_file, 'w') as f:
                f.write("; Outline-only G-code\n")
                f.write("G21 ; mm units\n")
                f.write("G90 ; absolute positioning\n")
                f.write(f"G1 F{feed_rate}\n")
                
                if merged.geom_type == "Polygon":
                    polys = [merged]
                else:
                    polys = list(merged.geoms)
                    
                for poly in polys:
                    boundaries = [poly.exterior] + list(poly.interiors)
                    for boundary in boundaries:
                        line = LineString(boundary.coords).simplify(SIMPLIFY_TOL, preserve_topology=False)
                        coords = list(line.coords)
                        if len(coords) < 2:
                            continue
                            
                        x0, y0 = coords[0]
                        f.write(f"G0 Z{PEN_UP_Z:.2f}\n")
                        f.write(f"G0 X{x0:.2f} Y{y0:.2f}\n")
                        f.write(f"G1 Z{PEN_DOWN_Z:.2f}\n")
                        
                        for (x, y) in coords[1:]:
                            f.write(f"G1 X{x:.2f} Y{y:.2f}\n")
                            
                        f.write(f"G0 Z{PEN_UP_Z:.2f}\n")
                
                f.write("M2 ; end\n")
            
            return True
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to convert SVG to G-code: {str(e)}")
            return False
    
    def convert(self):
        input_path = self.input_path.get()
        output_dir = self.output_dir.get()
        output_name = self.output_filename.get()
        
        if not input_path or not os.path.isfile(input_path):
            messagebox.showerror("Error", "Please select a valid input image file.")
            return
            
        if not output_dir or not os.path.isdir(output_dir):
            messagebox.showerror("Error", "Please select a valid output directory.")
            return
            
        if not output_name:
            messagebox.showerror("Error", "Please enter an output filename.")
            return
        
        self.status_var.set("Converting image to SVG...")
        self.root.update()
        
        # Set up file paths
        svg_path = os.path.join(output_dir, f"{output_name}.svg")
        gcode_path = os.path.join(output_dir, f"{output_name}.gcode")
        
        # Convert image to SVG
        if not self.image_to_svg_outline(input_path, svg_path, self.threshold.get()):
            self.status_var.set("Conversion failed.")
            return
        
        # Convert SVG to G-code
        self.status_var.set("Converting SVG to G-code...")
        self.root.update()
        
        if not self.svg_to_gcode(svg_path, gcode_path, self.scale.get(), self.feed_rate.get()):
            self.status_var.set("G-code conversion failed.")
            return
        
        self.status_var.set("Conversion completed successfully!")
        
        # Normalize G-code
        self.status_var.set("Normalizing G-code...")
        self.root.update()
        
        target_size = 25.0  # mm, max dimension you want
        input_file1 = output_dir + "\\" + output_name + ".gcode"

        # Read lines
        with open(input_file1, "r") as f:
            lines = f.readlines()

        # Step 1: Find bounding box
        x_vals, y_vals = [], []
        for line in lines:
            matches = re.findall(r'([XY])([-+]?\d*\.?\d+)', line)
            for axis, val in matches:
                if axis == "X":
                    x_vals.append(float(val))
                elif axis == "Y":
                    y_vals.append(float(val))

        if not x_vals or not y_vals:
            raise ValueError("No X or Y values found in G-code!")

        xmin, xmax = min(x_vals), max(x_vals)
        ymin, ymax = min(y_vals), max(y_vals)

        width = xmax - xmin
        height = ymax - ymin
        max_dim = max(width, height)

        # Step 2: Compute dynamic scale
        scale = target_size / max_dim
        print(f"Bounding box: X[{xmin},{xmax}] Y[{ymin},{ymax}]")
        print(f"Computed scale: {scale}")

        # Step 3: Apply scale + normalization (shift to start at 0,0)
        scaled_lines = []
        for line in lines:
            def scale_match(match):
                axis = match.group(1)
                value = float(match.group(2))
                if axis == "X":
                    return f"X{(value - xmin) * scale:.2f}"
                elif axis == "Y":
                    return f"Y{(value - ymin) * scale:.2f}"
                else:  # Z, F unchanged
                    return f"{axis}{value}"

            newline = re.sub(r'([XYZF])([-+]?\d*\.?\d+)', scale_match, line)
            scaled_lines.append(newline)

        # Step 4: Write back
        with open(input_file1, "w") as f:
            f.writelines(scaled_lines)

        self.status_var.set("Normalization complete!")
        messagebox.showinfo("Success", f"G-code file saved as {input_file1}!")


if __name__ == "__main__":
    root = tk.Tk()
    app = ImageToGcodeApp(root)
    root.mainloop()