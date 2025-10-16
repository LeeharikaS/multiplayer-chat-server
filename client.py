# client.py
import socket
import threading
import json
import base64
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)


class ChatClient:
    def __init__(self, host='localhost', port=12345):
        self.host = host
        self.port = port
        self.client_socket = None
        self.username = None
        self.running = False
        self.current_room = 'general'

    def decrypt_message(self, encrypted_message):
        """Decrypt XOR encrypted message (matches server decryption)"""
        try:
            decoded = base64.b64decode(encrypted_message).decode()
            key = 42
            decrypted = ''.join(chr(ord(c) ^ key) for c in decoded)
            return decrypted
        except:
            return encrypted_message

    def connect_to_server(self, username):
        """Connect to the chat server"""
        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client_socket.connect((self.host, self.port))
            self.username = username

            # Send username to server
            username_info = {'username': username}
            self.client_socket.send(json.dumps(username_info).encode('utf-8'))

            self.running = True
            logging.info(f"Connected to server as {username}")
            return True

        except Exception as e:
            logging.error(f"Failed to connect to server: {e}")
            return False

    def receive_messages(self):
        """Receive messages from server in a separate thread"""
        while self.running:
            try:
                message_data = self.client_socket.recv(1024).decode('utf-8')
                if not message_data:
                    logging.info("Disconnected from server")
                    break

                message_info = json.loads(message_data)
                message_type = message_info.get('type', 'message')
                timestamp = message_info.get('timestamp', '')

                if message_type == 'private':
                    sender = message_info.get('from', 'Unknown')
                    decrypted_msg = self.decrypt_message(message_info['message'])
                    print(f"\n[PM from {sender}] {decrypted_msg}")

                elif message_type == 'system':
                    print(f"\n[System] {message_info['message']}")

                elif message_type == 'error':
                    print(f"\n[Error] {message_info['message']}")

                else:
                    # Regular message
                    decrypted_msg = self.decrypt_message(message_info['message'])
                    room = message_info.get('room', 'general')
                    print(f"\n[{room}] {decrypted_msg}")

                print("You: ", end='', flush=True)

            except json.JSONDecodeError:
                logging.warning("Received invalid JSON from server")
            except ConnectionResetError:
                logging.info("Connection reset by server")
                break
            except OSError:
                break
            except Exception as e:
                logging.error(f"Error receiving message: {e}")
                break

        self.running = False

    def send_message(self, message):
        """Send message to server"""
        if not self.running or not self.client_socket:
            logging.error("Not connected to server")
            return False

        try:
            message_info = {'message': message}
            self.client_socket.send(json.dumps(message_info).encode('utf-8'))
            return True
        except Exception as e:
            logging.error(f"Failed to send message: {e}")
            return False

    def start_chat(self):
        """Start the chat interface"""
        if not self.running:
            logging.error("Not connected to server")
            return

        # Start message receiving thread
        receive_thread = threading.Thread(target=self.receive_messages, daemon=True)
        receive_thread.start()

        print("\n" + "=" * 50)
        print("Welcome to the Chat Client!")
        print("Type /help for available commands")
        print("=" * 50)
        print("You: ", end='', flush=True)

        try:
            while self.running:
                message = input().strip()

                if not message:
                    continue

                if message.lower() in ['/quit', '/exit']:
                    break

                if not self.send_message(message):
                    break

        except KeyboardInterrupt:
            print("\nDisconnecting...")
        finally:
            self.disconnect()

    def disconnect(self):
        """Disconnect from server"""
        self.running = False
        if self.client_socket:
            try:
                self.client_socket.close()
            except:
                pass
        logging.info("Disconnected from server")


def main():
    print("Multiplayer Chat Client")
    print("-" * 25)

    host = input("Enter server host (default: localhost): ").strip() or 'localhost'
    port = input("Enter server port (default: 12345): ").strip()
    port = int(port) if port.isdigit() else 12345
    username = input("Enter your username: ").strip()

    if not username:
        print("Username cannot be empty!")
        return

    client = ChatClient(host, port)

    if client.connect_to_server(username):
        client.start_chat()
    else:
        print("Failed to connect to server. Please check the server address and try again.")


if __name__ == "__main__":
    main()