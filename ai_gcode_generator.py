import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk, ImageFilter
import os
import threading
import numpy as np
from scipy import ndimage
import requests
import io
import base64
import json


class ImageToGcodeApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Outline to G-code Converter")
        self.root.geometry("700x600")  # Increased height for new feature
        
        # Variables
        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.threshold = tk.IntVar(value=128)
        self.target_width_mm = tk.DoubleVar(value=25.0)
        self.feed_rate = tk.IntVar(value=1000)
        self.smoothness = tk.DoubleVar(value=2.0)  # Smoothing factor
        self.prompt_text = tk.StringVar()  # New: for text prompt
        
        # Preview variables
        self.original_image = None
        self.preview_image = None
        
        self.create_widgets()
        
    def create_widgets(self):
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Left frame - Controls
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        
        # Right frame - Preview
        preview_frame = ttk.LabelFrame(main_frame, text="Preview", width=300, height=300)
        preview_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        preview_frame.pack_propagate(False)
        
        # File selection
        ttk.Label(control_frame, text="Input Image:").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Entry(control_frame, textvariable=self.input_path, width=25).grid(row=0, column=1, pady=2, padx=(5,0))
        ttk.Button(control_frame, text="Browse", command=self.browse_input, width=8).grid(row=0, column=2, pady=2, padx=5)
        
        # NEW: Text to Image Generation
        ttk.Label(control_frame, text="Or Generate from Text:").grid(row=1, column=0, sticky="w", pady=(10,2))
        ttk.Entry(control_frame, textvariable=self.prompt_text, width=25).grid(row=1, column=1, pady=(10,2), padx=(5,0))
        ttk.Button(control_frame, text="Generate", command=self.generate_from_text, width=8).grid(row=1, column=2, pady=(10,2), padx=5)
        
        # Prompt hint
        ttk.Label(control_frame, text="Examples: 'scifi sheep', 'robot cat', 'geometric flower'", 
                 font=("Arial", 8), foreground="gray").grid(row=2, column=0, columnspan=3, sticky="w", pady=(0,10))
        
        ttk.Label(control_frame, text="Output G-code:").grid(row=3, column=0, sticky="w", pady=2)
        ttk.Entry(control_frame, textvariable=self.output_path, width=25).grid(row=3, column=1, pady=2, padx=(5,0))
        ttk.Button(control_frame, text="Browse", command=self.browse_output, width=8).grid(row=3, column=2, pady=2, padx=5)
        
        # Parameters
        ttk.Label(control_frame, text="Target Width (mm):").grid(row=4, column=0, sticky="w", pady=2)
        ttk.Spinbox(control_frame, from_=10, to=500, increment=10, 
                   textvariable=self.target_width_mm, width=10).grid(row=4, column=1, sticky="w", pady=2, padx=5)
        
        ttk.Label(control_frame, text="Feed Rate:").grid(row=5, column=0, sticky="w", pady=2)
        ttk.Spinbox(control_frame, from_=100, to=5000, increment=100, 
                   textvariable=self.feed_rate, width=10).grid(row=5, column=1, sticky="w", pady=2, padx=5)
        
        ttk.Label(control_frame, text="Smoothness:").grid(row=6, column=0, sticky="w", pady=2)
        ttk.Scale(control_frame, from_=0.1, to=5.0, variable=self.smoothness, 
                 orient=tk.HORIZONTAL, length=150).grid(row=6, column=1, columnspan=2, sticky="w", pady=2, padx=5)
        
        ttk.Label(control_frame, text="Threshold:").grid(row=7, column=0, sticky="w", pady=2)
        ttk.Scale(control_frame, from_=0, to=255, variable=self.threshold, 
                 orient=tk.HORIZONTAL, length=150).grid(row=7, column=1, columnspan=2, sticky="w", pady=2, padx=5)
        
        # Convert button
        ttk.Button(control_frame, text="Extract Outline to G-code", 
                  command=self.convert).grid(row=8, column=0, columnspan=3, pady=20, sticky="ew")
        
        # Preview area
        self.preview_label = ttk.Label(preview_frame, text="No image loaded", 
                                      background="white", anchor="center")
        self.preview_label.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Status
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(self.root, textvariable=self.status_var, 
                 relief=tk.SUNKEN, anchor=tk.W).pack(side=tk.BOTTOM, fill=tk.X)
    
    def browse_input(self):
        filename = filedialog.askopenfilename(
            title="Select Image",
            filetypes=(("Image files", "*.jpg *.jpeg *.png *.bmp *.gif"), ("All files", "*.*"))
        )
        if filename:
            self.input_path.set(filename)
            base_name = os.path.splitext(filename)[0] + ".gcode"
            self.output_path.set(base_name)
            self.load_preview(filename)
    
    def browse_output(self):
        filename = filedialog.asksaveasfilename(
            title="Save G-code As",
            defaultextension=".gcode",
            filetypes=(("G-code files", "*.gcode"), ("All files", "*.*"))
        )
        if filename:
            self.output_path.set(filename)
    
    def generate_from_text(self):
        """NEW: Generate image from text prompt using Google Gemini API"""
        prompt = self.prompt_text.get().strip()
        if not prompt:
            messagebox.showerror("Error", "Please enter a text prompt")
            return
        
        thread = threading.Thread(target=self._generate_from_text_thread, args=(prompt,))
        thread.daemon = True
        thread.start()
    
    def _enhance_prompt(self, user_prompt):
        """NEW: Enhance user prompt with plotter-specific instructions for Gemini"""
        base_prompt = user_prompt
        
        # Add plotter-specific instructions for Gemini
        plotter_instructions = (
            "Create a minimal black and white line drawing with clear outlines, "
            "simple cartoon style, high contrast, suitable for a 2D plotter machine. "
            "No shading, no colors, no complex details, just clean outlines. "
            "Use thin lines only - thick lines will cause issues with the CNC machine. "
            "Return the image as a PNG with transparent background where possible."
        )
        
        # Combine user prompt with instructions
        enhanced_prompt = f"{base_prompt}. {plotter_instructions}"
        
        print(f"Original prompt: {user_prompt}")
        print(f"Enhanced prompt: {enhanced_prompt}")
        
        return enhanced_prompt
    
    def _generate_from_text_thread(self, prompt):
        """NEW: Threaded function to generate image from text using Google Gemini API"""
        try:
            self.status_var.set("Generating image from text...")
            
            # Enhance the prompt with plotter-specific instructions
            enhanced_prompt = self._enhance_prompt(prompt)
            
            # Google Gemini API call
            api_key = os.environ.get("GEMINI_API_KEY") # User should set this env variable
            if not api_key:
                self.root.after(0, lambda: messagebox.showerror("Error", "Please set GEMINI_API_KEY environment variable"))
                return

            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
            
            
            headers = {
                "Content-Type": "application/json"
            }
            
            payload = {
                "contents": [
                    {
                        "parts": [
                            {
                                "text": enhanced_prompt
                            }
                        ]
                    }
                ]
            }
            
            response = requests.post(url, headers=headers, json=payload)
            
            if response.status_code == 200:
                result = response.json()
                print("API Response received")  # Debug
                
                # Extract image data from Gemini API response
                image_data = self._extract_image_from_gemini_response(result)
                
                if image_data:
                    # Convert base64 to PIL Image
                    try:
                        # Remove the data:image/png;base64, prefix if present
                        if ',' in image_data:
                            image_data = image_data.split(',')[1]
                        
                        image_bytes = base64.b64decode(image_data)
                        image = Image.open(io.BytesIO(image_bytes))
                        
                        # Save to temporary file and update UI
                        temp_path = "generated_image.png"
                        image.save(temp_path)
                        
                        # Update in main thread
                        self.root.after(0, self._handle_generated_image, temp_path, image)
                        self.root.after(0, lambda: self.status_var.set("Image generated successfully!"))
                        
                    except Exception as e:
                        self.root.after(0, lambda: messagebox.showerror("Error", f"Failed to decode image: {str(e)}"))
                else:
                    # If no image in response, show the text response for debugging
                    error_msg = "No image data found in API response. The Gemini model may not support direct image generation.\n\n"
                    if 'candidates' in result and len(result['candidates']) > 0:
                        if 'content' in result['candidates'][0] and 'parts' in result['candidates'][0]['content']:
                            text_parts = result['candidates'][0]['content']['parts']
                            for part in text_parts:
                                if 'text' in part:
                                    error_msg += f"Model response: {part['text']}"
                    
                    self.root.after(0, lambda: messagebox.showerror("Error", error_msg))
            else:
                error_msg = f"API Error: {response.status_code} - {response.text}"
                self.root.after(0, lambda: messagebox.showerror("Error", error_msg))
                
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Error", f"Generation failed: {str(e)}"))
        finally:
            self.root.after(0, lambda: self.status_var.set("Ready"))
    
    def _extract_image_from_gemini_response(self, response_data):
        """NEW: Extract image data from Google Gemini API response"""
        try:
            print("Extracting image from Gemini response...")  # Debug
            print("Response keys:", response_data.keys())
            
            # Gemini API response structure
            if 'candidates' in response_data and len(response_data['candidates']) > 0:
                candidate = response_data['candidates'][0]
                print("Candidate keys:", candidate.keys())
                
                if 'content' in candidate and 'parts' in candidate['content']:
                    parts = candidate['content']['parts']
                    for part in parts:
                        print("Part keys:", part.keys())
                        
                        # Check for inline data (base64 image)
                        if 'inlineData' in part:
                            inline_data = part['inlineData']
                            if 'data' in inline_data and 'mimeType' in inline_data:
                                print("Found inline image data")
                                return inline_data['data']
                        
                        # Check for text that might contain image data
                        if 'text' in part:
                            print("Found text response instead of image")
                            # Gemini might return text explaining why it can't generate image
                            return None
            
            print("No image found in Gemini response")
            return None
            
        except Exception as e:
            print(f"Error extracting image from Gemini response: {e}")
            return None
    
    def _handle_generated_image(self, file_path, image):
        """NEW: Handle the generated image in the main thread"""
        self.input_path.set(file_path)
        self.original_image = image.convert('L')  # Convert to grayscale
        self.update_preview()
        messagebox.showinfo("Success", "Image generated successfully! You can now convert it to G-code.")
    
    def load_preview(self, filename):
        try:
            self.original_image = Image.open(filename).convert('L')
            self.update_preview()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load image: {e}")
    
    def update_preview(self):
        if not self.original_image:
            return
        
        # Create preview with current threshold
        binary_img = self.original_image.point(lambda x: 0 if x > self.threshold.get() else 255)
        
        # Apply edge detection for preview
        edges = binary_img.filter(ImageFilter.FIND_EDGES)
        preview_img = edges.convert('RGB')
        
        # Resize for display
        display_size = (280, 280)
        preview_img.thumbnail(display_size, Image.Resampling.LANCZOS)
        
        # Convert for tkinter
        self.preview_image = ImageTk.PhotoImage(preview_img)
        self.preview_label.config(image=self.preview_image, text="")
    
    def convert(self):
        if not self.input_path.get() or not os.path.isfile(self.input_path.get()):
            messagebox.showerror("Error", "Please select a valid input image or generate one from text")
            return
        
        if not self.output_path.get():
            messagebox.showerror("Error", "Please select an output file")
            return
        
        thread = threading.Thread(target=self._convert_thread)
        thread.daemon = True
        thread.start()
    
    def _convert_thread(self):
        try:
            self.status_var.set("Converting...")
            
            # Load and process image
            img = Image.open(self.input_path.get()).convert('L')
            width_px, height_px = img.size
            
            # Apply threshold
            binary_img = img.point(lambda x: 0 if x > self.threshold.get() else 255)
            
            # Calculate scale factor to match target width in mm
            scale_x = self.target_width_mm.get() / width_px
            scale_y = scale_x  # Maintain aspect ratio
            
            # Extract smooth outlines and convert to G-code
            self._extract_outlines_to_gcode(binary_img, scale_x, scale_y)
            
            self.status_var.set("Conversion completed successfully!")
            messagebox.showinfo("Success", f"Outline G-code saved to: {self.output_path.get()}")
            
        except Exception as e:
            self.status_var.set("Conversion failed")
            messagebox.showerror("Error", f"Conversion failed: {str(e)}")
    
    def _extract_outlines_to_gcode(self, binary_img, scale_x, scale_y):
        """Extract smooth outlines from binary image and convert to G-code"""
        # Convert to numpy array for processing
        img_array = np.array(binary_img)
        
        # Invert so black becomes 1 (object) and white becomes 0 (background)
        binary_array = (img_array == 0).astype(int)
        
        # Find contours using marching squares algorithm
        contours = self._find_contours_marching_squares(binary_array)
        
        # Smooth contours
        smoothed_contours = []
        for contour in contours:
            if len(contour) > 10:  # Only keep substantial contours
                smoothed = self._smooth_contour(contour, self.smoothness.get())
                smoothed_contours.append(smoothed)
        
        # Write G-code
        with open(self.output_path.get(), 'w') as f:
            # Header
            f.write("; Outline G-code\n")
            f.write("G21 ; mm units\n")
            f.write("G90 ; absolute positioning\n")
            f.write("G28 ; home\n")
            f.write("G0 Z1 F500 ; pen up\n")
            f.write(f"G1 F{self.feed_rate.get()}\n\n")
            
            # Draw each contour
            for i, contour in enumerate(smoothed_contours):
                if len(contour) < 3:
                    continue
                    
                f.write(f"; Contour {i+1}\n")
                
                # Move to start point
                start_x, start_y = contour[0]
                f.write(f"G0 X{start_x * scale_x:.2f} Y{start_y * scale_y:.2f}\n")
                f.write("G1 Z0 ; pen down\n")
                
                # Draw contour
                for x, y in contour[1:]:
                    f.write(f"G1 X{x * scale_x:.2f} Y{y * scale_y:.2f}\n")
                
                # Close the contour
                f.write(f"G1 X{start_x * scale_x:.2f} Y{start_y * scale_y:.2f}\n")
                f.write("G0 Z1 ; pen up\n\n")
            
            # Footer
            f.write("G0 X0 Y0\n")
            f.write("M2 ; end\n")
    
    def _find_contours_marching_squares(self, binary_array):
        """Find contours using a simplified marching squares approach"""
        contours = []
        height, width = binary_array.shape
        visited = np.zeros_like(binary_array, dtype=bool)
        
        # Directions: right, down, left, up
        directions = [(1, 0), (0, 1), (-1, 0), (0, -1)]
        
        for y in range(height):
            for x in range(width):
                # Start a new contour if we find an unvisited edge pixel
                if binary_array[y, x] == 1 and not visited[y, x]:
                    contour = self._trace_contour(binary_array, visited, x, y)
                    if len(contour) > 2:
                        contours.append(contour)
        
        return contours
    
    def _trace_contour(self, binary_array, visited, start_x, start_y):
        """Trace a single contour using border following"""
        contour = []
        x, y = start_x, start_y
        direction = 0  # Start going right
        
        while True:
            # Add current point to contour
            contour.append((x, y))
            visited[y, x] = True
            
            # Check neighbors in clockwise order starting from current direction
            found = False
            for i in range(4):
                dir_idx = (direction + i) % 4
                dx, dy = [(1, 0), (0, 1), (-1, 0), (0, -1)][dir_idx]
                nx, ny = x + dx, y + dy
                
                # Check if neighbor is within bounds and is part of the object
                if (0 <= nx < binary_array.shape[1] and 0 <= ny < binary_array.shape[0] and 
                    binary_array[ny, nx] == 1):
                    x, y = nx, ny
                    direction = (dir_idx + 3) % 4  # Turn left relative to movement
                    found = True
                    break
            
            if not found or (x == start_x and y == start_y):
                break
        
        return contour
    
    def _smooth_contour(self, contour, smoothness):
        """Smooth a contour using simple averaging"""
        if len(contour) <= 3:
            return contour
        
        smoothed = []
        window_size = max(1, int(smoothness))
        
        for i in range(len(contour)):
            # Get neighborhood points
            start = max(0, i - window_size)
            end = min(len(contour), i + window_size + 1)
            neighborhood = contour[start:end]
            
            # Average the points
            avg_x = sum(p[0] for p in neighborhood) / len(neighborhood)
            avg_y = sum(p[1] for p in neighborhood) / len(neighborhood)
            smoothed.append((avg_x, avg_y))
        
        # Remove duplicate points
        unique_smoothed = []
        for point in smoothed:
            if not unique_smoothed or point != unique_smoothed[-1]:
                unique_smoothed.append(point)
        
        return unique_smoothed


if __name__ == "__main__":
    root = tk.Tk()
    app = ImageToGcodeApp(root)
    
    # Bind threshold changes to preview updates
    def update_preview(*args):
        app.update_preview()
    
    app.threshold.trace_add('write', update_preview)
    app.smoothness.trace_add('write', update_preview)
    
    root.mainloop()