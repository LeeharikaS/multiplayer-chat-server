# client_gui.py
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import socket
import threading
import json
import base64


class ChatClientGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Chat Client")
        self.root.geometry("600x500")

        self.client_socket = None
        self.running = False
        self.username = None

        self.setup_ui()

    def setup_ui(self):
        """Setup the user interface"""
        # Connection frame
        conn_frame = ttk.Frame(self.root, padding="10")
        conn_frame.grid(row=0, column=0, sticky=(tk.W, tk.E))

        ttk.Label(conn_frame, text="Host:").grid(row=0, column=0, sticky=tk.W)
        self.host_entry = ttk.Entry(conn_frame, width=15)
        self.host_entry.insert(0, "localhost")
        self.host_entry.grid(row=0, column=1, sticky=tk.W)

        ttk.Label(conn_frame, text="Port:").grid(row=0, column=2, sticky=tk.W, padx=(10, 0))
        self.port_entry = ttk.Entry(conn_frame, width=10)
        self.port_entry.insert(0, "12345")
        self.port_entry.grid(row=0, column=3, sticky=tk.W)

        ttk.Label(conn_frame, text="Username:").grid(row=0, column=4, sticky=tk.W, padx=(10, 0))
        self.username_entry = ttk.Entry(conn_frame, width=15)
        self.username_entry.grid(row=0, column=5, sticky=tk.W)

        self.connect_btn = ttk.Button(conn_frame, text="Connect", command=self.connect_to_server)
        self.connect_btn.grid(row=0, column=6, padx=(10, 0))

        # Chat display
        self.chat_display = scrolledtext.ScrolledText(self.root, width=70, height=20, state=tk.DISABLED)
        self.chat_display.grid(row=1, column=0, padx=10, pady=10, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Message input
        input_frame = ttk.Frame(self.root, padding="10")
        input_frame.grid(row=2, column=0, sticky=(tk.W, tk.E))

        self.message_entry = ttk.Entry(input_frame, width=50)
        self.message_entry.grid(row=0, column=0, sticky=(tk.W, tk.E))
        self.message_entry.bind('<Return>', self.send_message_event)

        self.send_btn = ttk.Button(input_frame, text="Send", command=self.send_message)
        self.send_btn.grid(row=0, column=1, padx=(10, 0))

        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)
        input_frame.columnconfigure(0, weight=1)

    def connect_to_server(self):
        """Connect to the chat server"""
        host = self.host_entry.get().strip()
        port = self.port_entry.get().strip()
        username = self.username_entry.get().strip()

        if not all([host, port, username]):
            messagebox.showerror("Error", "Please fill in all fields")
            return

        try:
            port = int(port)
        except ValueError:
            messagebox.showerror("Error", "Port must be a number")
            return

        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client_socket.connect((host, port))
            self.username = username

            # Send username to server
            username_info = {'username': username}
            self.client_socket.send(json.dumps(username_info).encode('utf-8'))

            self.running = True
            self.connect_btn.config(text="Disconnect", command=self.disconnect)
            self.host_entry.config(state=tk.DISABLED)
            self.port_entry.config(state=tk.DISABLED)
            self.username_entry.config(state=tk.DISABLED)

            # Start message receiving thread
            receive_thread = threading.Thread(target=self.receive_messages, daemon=True)
            receive_thread.start()

            self.display_message("System", f"Connected to server as {username}")

        except Exception as e:
            messagebox.showerror("Connection Error", f"Failed to connect: {e}")

    def decrypt_message(self, encrypted_message):
        """Decrypt XOR encrypted message"""
        try:
            decoded = base64.b64decode(encrypted_message).decode()
            key = 42
            decrypted = ''.join(chr(ord(c) ^ key) for c in decoded)
            return decrypted
        except:
            return encrypted_message

    def receive_messages(self):
        """Receive messages from server"""
        while self.running:
            try:
                message_data = self.client_socket.recv(1024).decode('utf-8')
                if not message_data:
                    break

                message_info = json.loads(message_data)
                self.process_server_message(message_info)

            except (json.JSONDecodeError, ConnectionResetError, OSError):
                break
            except Exception:
                break

        if self.running:  # Unexpected disconnect
            self.root.after(0, self.handle_disconnect)

    def process_server_message(self, message_info):
        """Process message received from server"""
        message_type = message_info.get('type', 'message')

        if message_type == 'private':
            sender = message_info.get('from', 'Unknown')
            decrypted_msg = self.decrypt_message(message_info['message'])
            self.root.after(0, lambda: self.display_message(f"PM from {sender}", decrypted_msg))

        elif message_type == 'system':
            self.root.after(0, lambda: self.display_message("System", message_info['message']))

        elif message_type == 'error':
            self.root.after(0, lambda: self.display_message("Error", message_info['message']))

        else:
            # Regular message
            decrypted_msg = self.decrypt_message(message_info['message'])
            room = message_info.get('room', 'general')
            self.root.after(0, lambda: self.display_message(f"[{room}]", decrypted_msg))

    def display_message(self, sender, message):
        """Display message in chat area"""
        self.chat_display.config(state=tk.NORMAL)
        self.chat_display.insert(tk.END, f"{sender}: {message}\n")
        self.chat_display.config(state=tk.DISABLED)
        self.chat_display.see(tk.END)

    def send_message_event(self, event):
        """Handle Enter key press in message entry"""
        self.send_message()

    def send_message(self):
        """Send message to server"""
        message = self.message_entry.get().strip()
        if not message or not self.running:
            return

        try:
            message_info = {'message': message}
            self.client_socket.send(json.dumps(message_info).encode('utf-8'))
            self.message_entry.delete(0, tk.END)
        except Exception as e:
            self.display_message("Error", f"Failed to send message: {e}")

    def handle_disconnect(self):
        """Handle server disconnection"""
        self.display_message("System", "Disconnected from server")
        self.disconnect()

    def disconnect(self):
        """Disconnect from server"""
        self.running = False
        if self.client_socket:
            try:
                self.client_socket.close()
            except:
                pass

        self.connect_btn.config(text="Connect", command=self.connect_to_server)
        self.host_entry.config(state=tk.NORMAL)
        self.port_entry.config(state=tk.NORMAL)
        self.username_entry.config(state=tk.NORMAL)

    def on_closing(self):
        """Handle window closing"""
        self.disconnect()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    client_gui = ChatClientGUI(root)
    root.protocol("WM_DELETE_WINDOW", client_gui.on_closing)
    root.mainloop()