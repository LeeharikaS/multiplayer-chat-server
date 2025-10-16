# server.py
import socket
import threading
import json
import hashlib
import hmac
import base64
from datetime import datetime
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('chat_server.log'),
        logging.StreamHandler()
    ]
)


class ChatServer:
    def __init__(self, host='localhost', port=12345):
        self.host = host
        self.port = port
        self.clients = {}  # Format: {client_socket: {'username': '', 'address': ''}}
        self.rooms = {'general': set()}  # Chat rooms functionality
        self.server_socket = None
        self.running = False
        self.secret_key = b'your-secret-key-change-in-production'  # For message signing

        # Initialize server socket
        self.setup_server()

    def setup_server(self):
        """Initialize the server socket"""
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.host, self.port))
            self.server_socket.listen(5)
            logging.info(f"Server started on {self.host}:{self.port}")
        except Exception as e:
            logging.error(f"Failed to setup server: {e}")
            raise

    def generate_message_signature(self, message):
        """Generate HMAC signature for message integrity"""
        return hmac.new(
            self.secret_key,
            message.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()

    def verify_message_signature(self, message, signature):
        """Verify message integrity using HMAC"""
        expected_signature = self.generate_message_signature(message)
        return hmac.compare_digest(expected_signature, signature)

    def encrypt_message(self, message):
        """Simple XOR encryption for demonstration (use proper encryption in production)"""
        # This is a basic example - consider using proper encryption like AES
        key = 42  # Simple XOR key
        encrypted = ''.join(chr(ord(c) ^ key) for c in message)
        return base64.b64encode(encrypted.encode()).decode()

    def decrypt_message(self, encrypted_message):
        """Decrypt XOR encrypted message"""
        try:
            decoded = base64.b64decode(encrypted_message).decode()
            key = 42
            decrypted = ''.join(chr(ord(c) ^ key) for c in decoded)
            return decrypted
        except:
            return encrypted_message  # Return as-is if decryption fails

    def broadcast_message(self, message, sender_socket=None, room='general'):
        """Broadcast message to all clients in a room"""
        encrypted_msg = self.encrypt_message(message)
        signature = self.generate_message_signature(encrypted_msg)

        packet = {
            'message': encrypted_msg,
            'signature': signature,
            'timestamp': datetime.now().isoformat(),
            'room': room
        }

        packet_json = json.dumps(packet)

        disconnected_clients = []
        for client_socket, client_info in self.clients.items():
            try:
                if client_socket != sender_socket and room in self.rooms and client_socket in self.rooms[room]:
                    client_socket.send(packet_json.encode('utf-8'))
            except (BrokenPipeError, ConnectionResetError, OSError):
                logging.warning(f"Client {client_info.get('username', 'Unknown')} disconnected unexpectedly")
                disconnected_clients.append(client_socket)

        # Clean up disconnected clients
        for client in disconnected_clients:
            self.remove_client(client)

    def handle_private_message(self, target_username, message, sender_socket):
        """Send private message to specific user"""
        sender_username = self.clients[sender_socket]['username']
        encrypted_msg = self.encrypt_message(message)
        signature = self.generate_message_signature(encrypted_msg)

        packet = {
            'message': encrypted_msg,
            'signature': signature,
            'timestamp': datetime.now().isoformat(),
            'type': 'private',
            'from': sender_username
        }

        packet_json = json.dumps(packet)

        # Find target client
        for client_socket, client_info in self.clients.items():
            if client_info['username'] == target_username:
                try:
                    client_socket.send(packet_json.encode('utf-8'))
                    # Also send confirmation to sender
                    confirmation = {
                        'message': f"Private message sent to {target_username}",
                        'type': 'system',
                        'timestamp': datetime.now().isoformat()
                    }
                    sender_socket.send(json.dumps(confirmation).encode('utf-8'))
                    return True
                except:
                    self.remove_client(client_socket)
                    return False

        # Target not found
        error_msg = {
            'message': f"User {target_username} not found or offline",
            'type': 'error',
            'timestamp': datetime.now().isoformat()
        }
        sender_socket.send(json.dumps(error_msg).encode('utf-8'))
        return False

    def handle_client_command(self, command, client_socket):
        """Handle special client commands"""
        parts = command.split()
        cmd = parts[0].lower() if parts else ""

        if cmd == '/join':
            if len(parts) > 1:
                room_name = parts[1]
                self.join_room(room_name, client_socket)
            else:
                self.send_system_message(client_socket, "Usage: /join <room_name>")

        elif cmd == '/leave':
            if len(parts) > 1:
                room_name = parts[1]
                self.leave_room(room_name, client_socket)
            else:
                self.leave_room('general', client_socket)

        elif cmd == '/list':
            rooms_list = ", ".join(self.rooms.keys())
            self.send_system_message(client_socket, f"Available rooms: {rooms_list}")

        elif cmd == '/users':
            if len(parts) > 1:
                room_name = parts[1]
                users = self.get_room_users(room_name)
            else:
                users = self.get_room_users('general')
            self.send_system_message(client_socket, f"Users: {', '.join(users)}")

        elif cmd == '/whisper' or cmd == '/w':
            if len(parts) >= 3:
                target_user = parts[1]
                private_message = ' '.join(parts[2:])
                self.handle_private_message(target_user, private_message, client_socket)
            else:
                self.send_system_message(client_socket, "Usage: /whisper <username> <message>")

        elif cmd == '/help':
            help_text = """
Available Commands:
/join <room> - Join a chat room
/leave <room> - Leave a chat room
/list - List all available rooms
/users [room] - List users in room
/whisper <user> <msg> - Send private message
/help - Show this help
            """
            self.send_system_message(client_socket, help_text)

        else:
            self.send_system_message(client_socket, f"Unknown command: {cmd}. Type /help for available commands.")

    def join_room(self, room_name, client_socket):
        """Add client to a chat room"""
        if room_name not in self.rooms:
            self.rooms[room_name] = set()

        # Leave current rooms (simplified - join one room at a time)
        for room in self.rooms:
            if client_socket in self.rooms[room]:
                self.rooms[room].remove(client_socket)

        self.rooms[room_name].add(client_socket)
        username = self.clients[client_socket]['username']
        self.send_system_message(client_socket, f"Joined room: {room_name}")
        self.broadcast_message(f"{username} joined the room", room=room_name)

    def leave_room(self, room_name, client_socket):
        """Remove client from a chat room"""
        if room_name in self.rooms and client_socket in self.rooms[room_name]:
            self.rooms[room_name].remove(client_socket)
            username = self.clients[client_socket]['username']
            self.send_system_message(client_socket, f"Left room: {room_name}")
            self.broadcast_message(f"{username} left the room", room=room_name)

    def get_room_users(self, room_name):
        """Get list of usernames in a room"""
        if room_name not in self.rooms:
            return []
        return [self.clients[socket]['username'] for socket in self.rooms[room_name]]

    def send_system_message(self, client_socket, message):
        """Send system message to specific client"""
        system_msg = {
            'message': message,
            'type': 'system',
            'timestamp': datetime.now().isoformat()
        }
        try:
            client_socket.send(json.dumps(system_msg).encode('utf-8'))
        except:
            self.remove_client(client_socket)

    def handle_client(self, client_socket, client_address):
        """Handle individual client connection"""
        username = None
        try:
            # Receive username
            username_data = client_socket.recv(1024).decode('utf-8')
            if not username_data:
                return

            username_info = json.loads(username_data)
            username = username_info.get('username', f'User{client_address[1]}')

            # Check if username already exists
            existing_usernames = [info['username'] for info in self.clients.values()]
            if username in existing_usernames:
                username = f"{username}_{client_address[1]}"

            # Add client to collection
            self.clients[client_socket] = {
                'username': username,
                'address': client_address,
                'join_time': datetime.now()
            }

            # Add to general room
            self.rooms['general'].add(client_socket)

            logging.info(f"New connection: {username} from {client_address}")
            self.broadcast_message(f"{username} joined the chat!", room='general')
            self.send_system_message(client_socket, f"Welcome to the chat server, {username}!")

            # Main message handling loop
            while self.running:
                message_data = client_socket.recv(1024).decode('utf-8')
                if not message_data:
                    break

                try:
                    message_info = json.loads(message_data)
                    message_content = message_info.get('message', '')

                    # Check if it's a command
                    if message_content.startswith('/'):
                        self.handle_client_command(message_content, client_socket)
                    else:
                        # Regular message
                        formatted_message = f"{username}: {message_content}"
                        current_room = 'general'  # Default room
                        for room, clients in self.rooms.items():
                            if client_socket in clients:
                                current_room = room
                                break

                        self.broadcast_message(formatted_message, client_socket, current_room)

                except json.JSONDecodeError:
                    logging.warning(f"Invalid JSON received from {username}")

        except (ConnectionResetError, BrokenPipeError, OSError):
            logging.info(f"Client {username} disconnected")
        except Exception as e:
            logging.error(f"Error handling client {username}: {e}")
        finally:
            self.remove_client(client_socket, username)

    def remove_client(self, client_socket, username=None):
        """Remove client from server"""
        if client_socket in self.clients:
            if not username:
                username = self.clients[client_socket]['username']

            # Remove from all rooms
            for room in self.rooms:
                if client_socket in self.rooms[room]:
                    self.rooms[room].remove(client_socket)
                    self.broadcast_message(f"{username} left the chat!", room=room)

            # Remove from clients list
            del self.clients[client_socket]

            try:
                client_socket.close()
            except:
                pass

            logging.info(f"Client {username} removed from server")

    def start_server(self):
        """Start the chat server"""
        self.running = True
        logging.info("Server is running and accepting connections...")

        try:
            while self.running:
                try:
                    client_socket, client_address = self.server_socket.accept()

                    # Start new thread for each client
                    client_thread = threading.Thread(
                        target=self.handle_client,
                        args=(client_socket, client_address),
                        daemon=True
                    )
                    client_thread.start()

                except OSError:
                    # Server socket closed
                    break

        except KeyboardInterrupt:
            logging.info("Server shutdown requested")
        finally:
            self.shutdown_server()

    def shutdown_server(self):
        """Gracefully shutdown the server"""
        self.running = False
        logging.info("Shutting down server...")

        # Notify all clients
        shutdown_msg = {
            'message': "Server is shutting down. Goodbye!",
            'type': 'system',
            'timestamp': datetime.now().isoformat()
        }
        shutdown_json = json.dumps(shutdown_msg)

        for client_socket in list(self.clients.keys()):
            try:
                client_socket.send(shutdown_json.encode('utf-8'))
                client_socket.close()
            except:
                pass

        if self.server_socket:
            self.server_socket.close()

        logging.info("Server shutdown complete")


if __name__ == "__main__":
    server = ChatServer()
    server.start_server()