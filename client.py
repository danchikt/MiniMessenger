from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.clock import Clock
import requests
import threading
import json
from datetime import datetime

class DialogChatApp(App):
    username = ""
    password = ""
    token = None
    server_ip = "192.168.0.115"  # ТВОЙ IP
    current_chat = None
    
    def build(self):
        self.main_layout = BoxLayout(orientation='vertical')
        
        # Экран входа
        self.login_layout = BoxLayout(orientation='vertical', spacing=15, padding=50)
        self.login_layout.add_widget(Label(text='DIALOG CHAT', font_size='28sp'))
        
        self.username_input = TextInput(hint_text='Имя пользователя', multiline=False, size_hint_y=None, height=50)
        self.login_layout.add_widget(self.username_input)
        
        self.password_input = TextInput(hint_text='Пароль', password=True, multiline=False, size_hint_y=None, height=50)
        self.login_layout.add_widget(self.password_input)
        
        btn_login = Button(text='ВОЙТИ', size_hint_y=None, height=50)
        btn_login.bind(on_press=self.do_login)
        self.login_layout.add_widget(btn_login)
        
        btn_register = Button(text='РЕГИСТРАЦИЯ', size_hint_y=None, height=50)
        btn_register.bind(on_press=self.do_register)
        self.login_layout.add_widget(btn_register)
        
        self.status_label = Label(text='', size_hint_y=None, height=30)
        self.login_layout.add_widget(self.status_label)
        
        # Экран чата
        self.chat_layout = BoxLayout(orientation='vertical')
        
        self.chat_header = BoxLayout(size_hint_y=None, height=50)
        self.chat_header.add_widget(Label(text='Dialog Chat'))
        self.chat_layout.add_widget(self.chat_header)
        
        self.messages_scroll = ScrollView()
        self.messages_list = GridLayout(cols=1, size_hint_y=None, spacing=5, padding=[10, 10])
        self.messages_list.bind(minimum_height=self.messages_list.setter('height'))
        self.messages_scroll.add_widget(self.messages_list)
        self.chat_layout.add_widget(self.messages_scroll)
        
        input_area = BoxLayout(size_hint_y=None, height=50)
        self.msg_input = TextInput(hint_text='Сообщение...', multiline=False, size_hint_x=0.8)
        send_btn = Button(text='Отправить', size_hint_x=0.2)
        send_btn.bind(on_press=self.send_message)
        input_area.add_widget(self.msg_input)
        input_area.add_widget(send_btn)
        self.chat_layout.add_widget(input_area)
        
        self.main_layout.add_widget(self.login_layout)
        return self.main_layout
    
    def show_status(self, text, is_error=False):
        self.status_label.text = text
        Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', ''), 3)
    
    def do_login(self, instance):
        username = self.username_input.text.strip()
        password = self.password_input.text
        
        if not username or not password:
            self.show_status("Заполните все поля!", True)
            return
        
        self.show_status("Подключение...")
        
        def login_thread():
            try:
                resp = requests.post(f'http://{self.server_ip}:8000/login', 
                                    json={'username': username, 'password': password},
                                    timeout=5)
                
                if resp.status_code == 200:
                    data = resp.json()
                    self.token = data['token']
                    self.username = username
                    Clock.schedule_once(lambda dt: self.login_success())
                else:
                    error = resp.json().get('error', 'Ошибка')
                    Clock.schedule_once(lambda dt: self.show_status(f"Ошибка: {error}", True))
            except requests.exceptions.ConnectionError:
                Clock.schedule_once(lambda dt: self.show_status(f"Сервер не найден! IP: {self.server_ip}", True))
            except Exception as e:
                Clock.schedule_once(lambda dt: self.show_status(f"Ошибка: {e}", True))
        
        threading.Thread(target=login_thread).start()
    
    def do_register(self, instance):
        username = self.username_input.text.strip()
        password = self.password_input.text
        
        if not username or not password:
            self.show_status("Заполните все поля!", True)
            return
        
        self.show_status("Регистрация...")
        
        def register_thread():
            try:
                resp = requests.post(f'http://{self.server_ip}:8000/register',
                                    json={'username': username, 'password': password},
                                    timeout=5)
                
                if resp.status_code == 200:
                    Clock.schedule_once(lambda dt: self.show_status("Регистрация успешна! Теперь войдите"))
                    Clock.schedule_once(lambda dt: setattr(self.password_input, 'text', ''), 1)
                else:
                    error = resp.json().get('error', 'Ошибка')
                    Clock.schedule_once(lambda dt: self.show_status(f"Ошибка: {error}", True))
            except requests.exceptions.ConnectionError:
                Clock.schedule_once(lambda dt: self.show_status(f"Сервер не найден! IP: {self.server_ip}", True))
            except Exception as e:
                Clock.schedule_once(lambda dt: self.show_status(f"Ошибка: {e}", True))
        
        threading.Thread(target=register_thread).start()
    
    def login_success(self):
        self.main_layout.clear_widgets()
        self.main_layout.add_widget(self.chat_layout)
        self.add_message("Система", f"Добро пожаловать, {self.username}!")
        self.load_users()
    
    def add_message(self, sender, text):
        msg = Label(text=f"{sender}: {text}", size_hint_y=None, height=40)
        self.messages_list.add_widget(msg)
        Clock.schedule_once(lambda dt: setattr(self.messages_scroll, 'scroll_y', 0), 0.1)
    
    def load_users(self):
        try:
            resp = requests.get(f'http://{self.server_ip}:8000/users', timeout=3)
            if resp.status_code == 200:
                users = resp.json().get('users', [])
                user_list = [u['username'] for u in users if u['username'] != self.username]
                self.add_message("Система", f"Пользователи онлайн: {', '.join(user_list) if user_list else 'никого'}")
        except:
            pass
    
    def send_message(self, instance):
        text = self.msg_input.text
        if text and self.token:
            def send_thread():
                try:
                    resp = requests.post(f'http://{self.server_ip}:8000/send',
                                        json={'from': self.username, 'to': 'all', 'text': text},
                                        timeout=3)
                    if resp.status_code == 200:
                        Clock.schedule_once(lambda dt: self.add_message(self.username, text))
                        Clock.schedule_once(lambda dt: setattr(self.msg_input, 'text', ''))
                except:
                    pass
            threading.Thread(target=send_thread).start()

if __name__ == '__main__':
    DialogChatApp().run()