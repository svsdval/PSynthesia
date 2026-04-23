import pygame
import mido
from mido import MidiFile, Message
import rtmidi
from collections import defaultdict
import sys
from dataclasses import dataclass
from typing import List, Set, Dict, Optional
import time

@dataclass
class Note:
    """Класс для представления MIDI ноты"""
    pitch: int
    start_time: float
    end_time: float
    velocity: int
    channel: int
    y_start_position: float = 0.0
    y_end_position: float = 0.0
    active: bool = False
    played: bool = False
    triggered: bool = False

@dataclass
class ChannelSettings:
    """Настройки канала"""
    visible: bool = True
    playback: bool = True
    learning: bool = False
    program: int = 0

@dataclass
class LightingSettings:
    """Настройки подсветки"""
    enabled: bool = False
    use_all_channels: bool = True
    channel: int = 0
    program: int = 0

class Button:
    """Простая кнопка для меню"""
    def __init__(self, x, y, width, height, text, font, color=(100, 100, 100), 
                 text_color=(255, 255, 255), hover_color=(150, 150, 150)):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.font = font
        self.color = color
        self.text_color = text_color
        self.hover_color = hover_color
        self.hovered = False
    
    def draw(self, surface, offset=(0, 0)):
        color = self.hover_color if self.hovered else self.color
        draw_rect = self.rect.move(offset[0], offset[1])
        pygame.draw.rect(surface, color, draw_rect)
        pygame.draw.rect(surface, (255, 255, 255), draw_rect, 2)
        
        text_surface = self.font.render(self.text, True, self.text_color)
        text_rect = text_surface.get_rect(center=draw_rect.center)
        surface.blit(text_surface, text_rect)
    
    def handle_event(self, event, offset=(0, 0)):
        if event.type == pygame.MOUSEMOTION:
            adjusted_pos = (event.pos[0] - offset[0], event.pos[1] - offset[1])
            self.hovered = self.rect.collidepoint(adjusted_pos)
            return False
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            adjusted_pos = (event.pos[0] - offset[0], event.pos[1] - offset[1])
            if self.rect.collidepoint(adjusted_pos):
                return True
        return False

class Checkbox:
    """Чекбокс для меню"""
    def __init__(self, x, y, size, text, font, checked=False):
        self.rect = pygame.Rect(x, y, size, size)
        self.text = text
        self.font = font
        self.checked = checked
        self.size = size
        self.label_rect = None
    
    def draw(self, surface):
        pygame.draw.rect(surface, (200, 200, 200), self.rect, 2)
        if self.checked:
            inner_rect = self.rect.inflate(-6, -6)
            pygame.draw.rect(surface, (100, 200, 100), inner_rect)
        
        text_surface = self.font.render(self.text, True, (255, 255, 255))
        text_pos = (self.rect.right + 10, self.rect.y)
        surface.blit(text_surface, text_pos)
        
        self.label_rect = pygame.Rect(text_pos[0], text_pos[1], 
                                       text_surface.get_width(), 
                                       text_surface.get_height())
    
    def handle_event(self, event, offset=(0, 0)):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            adjusted_pos = (event.pos[0] - offset[0], event.pos[1] - offset[1])
            if self.rect.collidepoint(adjusted_pos):
                self.checked = not self.checked
                return True
            if self.label_rect and self.label_rect.collidepoint(adjusted_pos):
                self.checked = not self.checked
                return True
        return False

class NumberInput:
    """Поле ввода числа"""
    def __init__(self, x, y, width, height, font, min_val=0, max_val=127, default=0):
        self.rect = pygame.Rect(x, y, width, height)
        self.font = font
        self.value = default
        self.min_val = min_val
        self.max_val = max_val
        self.focused = False
        self.text = str(default)
    
    def draw(self, surface):
        color = (100, 150, 200) if self.focused else (80, 80, 80)
        pygame.draw.rect(surface, color, self.rect)
        pygame.draw.rect(surface, (200, 200, 200), self.rect, 2)
        
        text_surface = self.font.render(self.text, True, (255, 255, 255))
        text_rect = text_surface.get_rect(center=self.rect.center)
        surface.blit(text_surface, text_rect)
    
    def handle_event(self, event, offset=(0, 0)):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            adjusted_pos = (event.pos[0] - offset[0], event.pos[1] - offset[1])
            self.focused = self.rect.collidepoint(adjusted_pos)
            return self.focused
        
        if self.focused and event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1] if self.text else ""
            elif event.key == pygame.K_RETURN:
                self.focused = False
                try:
                    val = int(self.text) if self.text else self.min_val
                    self.value = max(self.min_val, min(self.max_val, val))
                    self.text = str(self.value)
                except ValueError:
                    self.text = str(self.value)
                return True
            elif event.unicode.isdigit():
                self.text += event.unicode
        
        return False

class MIDIDeviceMenu:
    """Меню выбора MIDI устройств"""
    def __init__(self, screen, font, small_font):
        self.screen = screen
        self.font = font
        self.small_font = small_font
        self.active = False
        
        self.menu_rect = None
        self.content_rect = None
        self.scroll_offset = 0
        self.max_scroll = 0
        
        # Списки устройств
        self.output_ports = []
        self.input_ports = []
        self.lighting_ports = []
        
        # Выбранные устройства
        self.selected_outputs = set()
        self.selected_inputs = set()
        self.selected_lighting = -1
        
        # Чекбоксы
        self.output_checkboxes = []
        self.input_checkboxes = []
        self.lighting_checkboxes = []
        
        # Кнопки
        self.close_button = None
        self.apply_button = None
        
        self.result = None  # Результат выбора
        
        self.scan_devices()
        self.setup_ui()
    
    def scan_devices(self):
        """Сканирование доступных MIDI устройств"""
        # Сканируем выходы
        temp_out = rtmidi.MidiOut()
        self.output_ports = temp_out.get_ports()
        temp_out.close_port() if hasattr(temp_out, 'close_port') else None
        
        # Сканируем входы
        temp_in = rtmidi.MidiIn()
        self.input_ports = temp_in.get_ports()
        temp_in.close_port() if hasattr(temp_in, 'close_port') else None
        
        # Для подсветки используем те же выходы
        self.lighting_ports = self.output_ports.copy()
    
    def setup_ui(self):
        """Настройка UI элементов"""
        width, height = self.screen.get_size()
        menu_width = min(900, width - 100)
        menu_height = min(700, height - 100)
        menu_x = (width - menu_width) // 2
        menu_y = (height - menu_height) // 2
        
        self.menu_rect = pygame.Rect(menu_x, menu_y, menu_width, menu_height)
        
        # Кнопки
        button_y = menu_height - 60
        self.apply_button = Button(
            20, button_y, 150, 40, "Apply", self.font,
            color=(50, 150, 50), hover_color=(70, 200, 70)
        )
        
        self.close_button = Button(
            menu_width - 170, button_y, 150, 40, "Cancel", self.font,
            color=(150, 50, 50), hover_color=(200, 70, 70)
        )
        
        # Область контента
        self.content_rect = pygame.Rect(0, 60, menu_width, menu_height - 130)
        
        # Создаём чекбоксы
        self.create_checkboxes()
    
    def create_checkboxes(self):
        """Создание чекбоксов для устройств"""
        y = 20
        checkbox_size = 20
        
        # Заголовок "MIDI Outputs"
        y += 30
        
        self.output_checkboxes = []
        for i, port in enumerate(self.output_ports):
            # Укорачиваем имя если слишком длинное
            display_name = port if len(port) < 60 else port[:57] + "..."
            checkbox = Checkbox(20, y, checkbox_size, display_name, self.small_font,
                              checked=(i in self.selected_outputs))
            self.output_checkboxes.append(checkbox)
            y += 35
        
        # Заголовок "MIDI Inputs"
        y += 40
        
        self.input_checkboxes = []
        for i, port in enumerate(self.input_ports):
            display_name = port if len(port) < 60 else port[:57] + "..."
            checkbox = Checkbox(20, y, checkbox_size, display_name, self.small_font,
                              checked=(i in self.selected_inputs))
            self.input_checkboxes.append(checkbox)
            y += 35
        
        # Заголовок "Lighting Output"
        y += 40
        
        self.lighting_checkboxes = []
        for i, port in enumerate(self.lighting_ports):
            display_name = port if len(port) < 60 else port[:57] + "..."
            checkbox = Checkbox(20, y, checkbox_size, display_name, self.small_font,
                              checked=(i == self.selected_lighting))
            self.lighting_checkboxes.append(checkbox)
            y += 35
        
        # Вычисляем максимальный скролл
        content_height = y + 20
        self.max_scroll = max(0, content_height - self.content_rect.height)
    
    def open(self):
        """Открыть меню"""
        self.active = True
        self.result = None
        self.scan_devices()
        self.setup_ui()
    
    def close(self):
        """Закрыть меню без применения"""
        self.active = False
        self.result = None
    
    def apply(self):
        """Применить выбор и закрыть"""
        # Собираем выбранные устройства
        selected_out_indices = []
        for i, checkbox in enumerate(self.output_checkboxes):
            if checkbox.checked:
                selected_out_indices.append(i)
        
        selected_in_indices = []
        for i, checkbox in enumerate(self.input_checkboxes):
            if checkbox.checked:
                selected_in_indices.append(i)
        
        selected_light_index = -1
        for i, checkbox in enumerate(self.lighting_checkboxes):
            if checkbox.checked:
                selected_light_index = i
                break
        
        self.result = {
            'outputs': selected_out_indices,
            'inputs': selected_in_indices,
            'lighting': selected_light_index
        }
        
        self.active = False
    
    def handle_event(self, event):
        """Обработка событий меню"""
        if not self.active:
            return False
        
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close()
            return True
        
        # Скролл
        if event.type == pygame.MOUSEWHEEL:
            if self.menu_rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_offset = max(0, min(self.max_scroll, 
                                               self.scroll_offset - event.y * 30))
                return True
        
        offset = (self.menu_rect.x, self.menu_rect.y)
        
        # Кнопки
        if self.apply_button.handle_event(event, offset=offset):
            self.apply()
            return True
        
        if self.close_button.handle_event(event, offset=offset):
            self.close()
            return True
        
        # Чекбоксы (с учётом скролла)
        content_offset = (self.menu_rect.x, 
                         self.menu_rect.y + self.content_rect.y - self.scroll_offset)
        
        for i, checkbox in enumerate(self.output_checkboxes):
            if checkbox.handle_event(event, offset=content_offset):
                if checkbox.checked:
                    self.selected_outputs.add(i)
                else:
                    self.selected_outputs.discard(i)
                return True
        
        for i, checkbox in enumerate(self.input_checkboxes):
            if checkbox.handle_event(event, offset=content_offset):
                if checkbox.checked:
                    self.selected_inputs.add(i)
                else:
                    self.selected_inputs.discard(i)
                return True
        
        for i, checkbox in enumerate(self.lighting_checkboxes):
            if checkbox.handle_event(event, offset=content_offset):
                # Только один чекбокс для lighting
                if checkbox.checked:
                    for j, other_cb in enumerate(self.lighting_checkboxes):
                        if j != i:
                            other_cb.checked = False
                    self.selected_lighting = i
                else:
                    self.selected_lighting = -1
                return True
        
        # Блокируем события
        if event.type in [pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, 
                         pygame.MOUSEMOTION, pygame.KEYDOWN]:
            return True
        
        return False
    
    def draw(self):
        """Отрисовка меню"""
        if not self.active:
            return
        
        # Затемнённый фон
        overlay = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 200))
        self.screen.blit(overlay, (0, 0))
        
        # Фон меню
        pygame.draw.rect(self.screen, (30, 30, 40), self.menu_rect)
        pygame.draw.rect(self.screen, (100, 100, 120), self.menu_rect, 3)
        
        # Заголовок
        title = self.font.render("MIDI Device Settings", True, (255, 255, 255))
        title_rect = title.get_rect(centerx=self.menu_rect.centerx, 
                                    y=self.menu_rect.y + 15)
        self.screen.blit(title, title_rect)
        
        # Создаём surface для контента
        content_height = (len(self.output_checkboxes) + len(self.input_checkboxes) + 
                         len(self.lighting_checkboxes)) * 35 + 150
        content_surface = pygame.Surface((self.content_rect.width, content_height))
        content_surface.fill((30, 30, 40))
        
        # Рисуем секции на content_surface
        y = 20
        
        # MIDI Outputs
        section_title = self.small_font.render("MIDI Outputs (Playback):", True, (150, 200, 255))
        content_surface.blit(section_title, (20, y))
        y += 30
        
        if not self.output_ports:
            no_devices = self.small_font.render("No output devices found", True, (150, 150, 150))
            content_surface.blit(no_devices, (40, y))
            y += 30
        else:
            for checkbox in self.output_checkboxes:
                checkbox.draw(content_surface)
                y += 35
        
        # MIDI Inputs
        y += 20
        section_title = self.small_font.render("MIDI Inputs (Keyboard):", True, (150, 255, 150))
        content_surface.blit(section_title, (20, y))
        y += 30
        
        if not self.input_ports:
            no_devices = self.small_font.render("No input devices found", True, (150, 150, 150))
            content_surface.blit(no_devices, (40, y))
            y += 30
        else:
            for checkbox in self.input_checkboxes:
                checkbox.draw(content_surface)
                y += 35
        
        # Lighting Output
        y += 10
        section_title = self.small_font.render("Lighting Output (Optional):", True, (255, 255, 150))
        content_surface.blit(section_title, (20, y))
        y += 30
        
        if not self.lighting_ports:
            no_devices = self.small_font.render("No lighting devices found", True, (150, 150, 150))
            content_surface.blit(no_devices, (40, y))
        else:
            for checkbox in self.lighting_checkboxes:
                checkbox.draw(content_surface)
                y += 35
        
        # Отображаем видимую область контента
        visible_area = pygame.Rect(0, self.scroll_offset, 
                                   self.content_rect.width, 
                                   self.content_rect.height)
        
        self.screen.blit(content_surface, 
                        (self.menu_rect.x + self.content_rect.x, 
                         self.menu_rect.y + self.content_rect.y),
                        visible_area)
        
        # Кнопки
        self.apply_button.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        self.close_button.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        
        # Подсказка
        hint = self.small_font.render("Scroll with mouse wheel | ESC to cancel", 
                                     True, (150, 150, 150))
        hint_rect = hint.get_rect(centerx=self.menu_rect.centerx,
                                 bottom=self.menu_rect.bottom - 10)
        self.screen.blit(hint, hint_rect)

class LightingMenu:
    """Меню настроек подсветки"""
    def __init__(self, screen, font, small_font, lighting_settings: LightingSettings):
        self.screen = screen
        self.font = font
        self.small_font = small_font
        self.lighting_settings = lighting_settings
        self.active = False
        
        self.menu_rect = None
        self.close_button = None
        self.enabled_checkbox = None
        self.all_channels_checkbox = None
        self.channel_input = None
        self.program_input = None
        
        self.setup_ui()
    
    def setup_ui(self):
        """Настройка UI элементов"""
        width, height = self.screen.get_size()
        menu_width = min(500, width - 100)
        menu_height = min(400, height - 100)
        menu_x = (width - menu_width) // 2
        menu_y = (height - menu_height) // 2
        
        self.menu_rect = pygame.Rect(menu_x, menu_y, menu_width, menu_height)
        self.content_offset = (self.menu_rect.x, self.menu_rect.y + 50)
        
        self.close_button = Button(
            menu_width - 110, menu_height - 50,
            100, 40, "Close", self.font
        )
        
        self.enabled_checkbox = Checkbox(
            20, 60, 20, "Enable Lighting", self.small_font,
            self.lighting_settings.enabled
        )
        
        self.all_channels_checkbox = Checkbox(
            20, 100, 20, "Use All Channels", self.small_font,
            self.lighting_settings.use_all_channels
        )
        
        self.channel_input = NumberInput(
            20, 140, 80, 30, self.small_font,
            min_val=0, max_val=15, default=self.lighting_settings.channel
        )
        
        self.program_input = NumberInput(
            20, 200, 80, 30, self.small_font,
            min_val=0, max_val=127, default=self.lighting_settings.program
        )
    
    def open(self):
        """Открыть меню"""
        self.active = True
        self.setup_ui()
    
    def close(self):
        """Закрыть меню"""
        self.active = False
        self.lighting_settings.enabled = self.enabled_checkbox.checked
        self.lighting_settings.use_all_channels = self.all_channels_checkbox.checked
        self.lighting_settings.channel = self.channel_input.value
        self.lighting_settings.program = self.program_input.value
    
    def handle_event(self, event):
        """Обработка событий меню"""
        if not self.active:
            return False
        
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close()
            return True
        
        offset = (self.menu_rect.x, self.menu_rect.y)
        
        if self.close_button.handle_event(event, offset=offset):
            self.close()
            return True
        
        if self.enabled_checkbox.handle_event(event, offset=self.content_offset):
            return True
        if self.all_channels_checkbox.handle_event(event, offset=self.content_offset):
            return True
        if self.channel_input.handle_event(event, offset=self.content_offset):
            return True
        if self.program_input.handle_event(event, offset=self.content_offset):
            return True
        
        if event.type in [pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, 
                         pygame.MOUSEMOTION, pygame.KEYDOWN]:
            return True
        
        return False
    
    def draw(self):
        """Отрисовка меню"""
        if not self.active:
            return
        
        overlay = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))
        
        pygame.draw.rect(self.screen, (40, 40, 50), self.menu_rect)
        pygame.draw.rect(self.screen, (100, 100, 120), self.menu_rect, 3)
        
        title = self.font.render("Lighting Settings", True, (255, 255, 255))
        title_rect = title.get_rect(centerx=self.menu_rect.centerx, 
                                    y=self.menu_rect.y + 15)
        self.screen.blit(title, title_rect)
        
        content_surface = pygame.Surface((self.menu_rect.width, self.menu_rect.height - 100))
        content_surface.fill((40, 40, 50))
        
        self.enabled_checkbox.draw(content_surface)
        self.all_channels_checkbox.draw(content_surface)
        
        channel_label = self.small_font.render("Channel:", True, (255, 255, 255))
        content_surface.blit(channel_label, (110, 145))
        self.channel_input.draw(content_surface)
        
        program_label = self.small_font.render("Program:", True, (255, 255, 255))
        content_surface.blit(program_label, (110, 205))
        self.program_input.draw(content_surface)
        
        if not self.all_channels_checkbox.checked:
            hint = self.small_font.render(
                "Single channel mode - use specified channel/program",
                True, (150, 150, 150)
            )
            content_surface.blit(hint, (20, 260))
        else:
            hint = self.small_font.render(
                "All channels mode - preserve original channels/programs",
                True, (150, 150, 150)
            )
            content_surface.blit(hint, (20, 260))
        
        self.screen.blit(content_surface, 
                        (self.menu_rect.x, self.menu_rect.y + 50))
        
        self.close_button.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))

class ChannelMenu:
    """Меню настроек каналов"""
    def __init__(self, screen, font, small_font, channels_data: Dict[int, ChannelSettings], 
                 channel_colors: List[tuple]):
        self.screen = screen
        self.font = font
        self.small_font = small_font
        self.channels_data = channels_data
        self.channel_colors = channel_colors
        self.active = False
        
        self.scroll_offset = 0
        self.max_scroll = 0
        
        self.checkboxes = {}
        self.close_button = None
        self.menu_rect = None
        self.content_rect = None
        
        self.setup_ui()
    
    def setup_ui(self):
        """Настройка UI элементов"""
        width, height = self.screen.get_size()
        menu_width = min(800, width - 100)
        menu_height = min(600, height - 100)
        menu_x = (width - menu_width) // 2
        menu_y = (height - menu_height) // 2
        
        self.menu_rect = pygame.Rect(menu_x, menu_y, menu_width, menu_height)
        
        self.close_button = Button(
            menu_width - 110, menu_height - 50,
            100, 40, "Close", self.font
        )
        
        self.content_rect = pygame.Rect(
            0, 50,
            menu_width, menu_height - 100
        )
        
        self.checkboxes = {}
        y = 10
        checkbox_size = 20
        
        for channel in sorted(self.channels_data.keys()):
            settings = self.channels_data[channel]
            
            self.checkboxes[channel] = {
                'visible': Checkbox(20, y, checkbox_size, 
                                   f"Ch{channel}", self.small_font, 
                                   settings.visible),
                'playback': Checkbox(220, y, checkbox_size,
                                    "Play", self.small_font,
                                    settings.playback),
                'learning': Checkbox(370, y, checkbox_size,
                                    "Learn", self.small_font,
                                    settings.learning),
                'color_rect': pygame.Rect(150, y, 50, checkbox_size)
            }
            y += 35
        
        content_height = len(self.channels_data) * 35 + 50
        self.max_scroll = max(0, content_height - self.content_rect.height)
    
    def open(self):
        """Открыть меню"""
        self.active = True
        self.setup_ui()
    
    def close(self):
        """Закрыть меню"""
        self.active = False
        for channel, checkboxes in self.checkboxes.items():
            settings = self.channels_data[channel]
            settings.visible = checkboxes['visible'].checked
            settings.playback = checkboxes['playback'].checked
            settings.learning = checkboxes['learning'].checked
    
    def handle_event(self, event):
        """Обработка событий меню"""
        if not self.active:
            return False
        
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close()
            return True
        
        if event.type == pygame.MOUSEWHEEL:
            if self.menu_rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_offset = max(0, min(self.max_scroll, 
                                               self.scroll_offset - event.y * 20))
                return True
        
        if self.close_button.handle_event(event, offset=(self.menu_rect.x, self.menu_rect.y)):
            self.close()
            return True
        
        content_offset = (self.menu_rect.x, self.menu_rect.y + self.content_rect.y - self.scroll_offset)
        
        for channel, checkboxes in self.checkboxes.items():
            for checkbox_type, checkbox in checkboxes.items():
                if checkbox_type == 'color_rect':
                    continue
                    
                if checkbox.handle_event(event, offset=content_offset):
                    if checkbox_type == 'learning' and checkbox.checked:
                        for other_ch, other_boxes in self.checkboxes.items():
                            if other_ch != channel:
                                other_boxes['learning'].checked = False
                    return True
        
        if event.type in [pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, 
                         pygame.MOUSEMOTION, pygame.KEYDOWN]:
            return True
        
        return False
    
    def draw(self):
        """Отрисовка меню"""
        if not self.active:
            return
        
        overlay = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))
        
        pygame.draw.rect(self.screen, (40, 40, 50), self.menu_rect)
        pygame.draw.rect(self.screen, (100, 100, 120), self.menu_rect, 3)
        
        title = self.font.render("Channel Settings", True, (255, 255, 255))
        title_rect = title.get_rect(centerx=self.menu_rect.centerx, 
                                    y=self.menu_rect.y + 15)
        self.screen.blit(title, title_rect)
        
        content_height = len(self.channels_data) * 35 + 50
        content_surface = pygame.Surface((self.content_rect.width, content_height))
        content_surface.fill((40, 40, 50))
        
        for channel in sorted(self.checkboxes.keys()):
            checkboxes = self.checkboxes[channel]
            
            for cb_type, checkbox in checkboxes.items():
                if cb_type == 'color_rect':
                    continue
                checkbox.draw(content_surface)
            
            color_rect = checkboxes['color_rect']
            channel_color = self.channel_colors[channel % len(self.channel_colors)]
            pygame.draw.rect(content_surface, channel_color, color_rect)
            pygame.draw.rect(content_surface, (255, 255, 255), color_rect, 1)
        
        visible_area = pygame.Rect(0, self.scroll_offset, 
                                   self.content_rect.width, 
                                   self.content_rect.height)
        
        self.screen.blit(content_surface, 
                        (self.menu_rect.x + self.content_rect.x, 
                         self.menu_rect.y + self.content_rect.y),
                        visible_area)
        
        self.close_button.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        
        hint = self.small_font.render("Scroll with mouse wheel | ESC to close", 
                                     True, (150, 150, 150))
        hint_rect = hint.get_rect(centerx=self.menu_rect.centerx,
                                 y=self.menu_rect.bottom - 30)
        self.screen.blit(hint, hint_rect)

class ProgressBar:
    """Прогресс-бар воспроизведения"""
    def __init__(self, x, y, width, height):
        self.rect = pygame.Rect(x, y, width, height)
        self.progress = 0.0
        self.dragging = False
        self.hovered = False
    
    def set_progress(self, progress):
        self.progress = max(0.0, min(1.0, progress))
    
    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
            if self.dragging:
                x = max(0, min(event.pos[0] - self.rect.x, self.rect.width))
                return x / self.rect.width
        
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.dragging = True
                x = max(0, min(event.pos[0] - self.rect.x, self.rect.width))
                return x / self.rect.width
        
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
        
        return None
    
    def draw(self, screen, current_time, total_time):
        pygame.draw.rect(screen, (60, 60, 70), self.rect)
        
        if self.progress > 0:
            progress_width = int(self.rect.width * self.progress)
            progress_rect = pygame.Rect(self.rect.x, self.rect.y, 
                                        progress_width, self.rect.height)
            pygame.draw.rect(screen, (100, 150, 200), progress_rect)
        
        border_color = (150, 150, 150) if self.hovered else (100, 100, 100)
        pygame.draw.rect(screen, border_color, self.rect, 2)
        
        font = pygame.font.Font(None, 20)
        time_text = f"{self.format_time(current_time)} / {self.format_time(total_time)}"
        text_surface = font.render(time_text, True, (255, 255, 255))
        text_rect = text_surface.get_rect(center=self.rect.center)
        screen.blit(text_surface, text_rect)
    
    @staticmethod
    def format_time(seconds):
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

class SynthesiaClone:
    def __init__(self, width=1280, height=720):
        pygame.init()
        
        self.width = width
        self.height = height
        self.fullscreen = False
        self.screen = pygame.display.set_mode((width, height), pygame.RESIZABLE)
        pygame.display.set_caption("Synthesia Clone")
        
        self.progress_bar = None
        self.progress_bar_height = 35
        self.progress_bar_margin = 10
        
        self.keyboard_height = 150
        self.keyboard_y = 0
        self.white_key_width = 40
        self.black_key_width = 25
        self.black_key_height = 100
        
        self.midi_file: Optional[MidiFile] = None
        self.notes: List[Note] = []
        self.active_notes: Dict[int, List[Note]] = {}
        self.waiting_notes: Set[int] = set()
        self.channel_settings: Dict[int, ChannelSettings] = {}
        
        self.lighting_settings = LightingSettings()
        self.lit_notes: Dict[int, int] = {}
        
        self.playing = False
        self.paused = False
        self.current_time = 0.0
        self.total_time = 0.0
        self.last_update = 0.0
        self.scroll_speed = 200
        self.learning_mode = False
        self.learning_channels: Set[int] = set()
        
        self.play_line_offset = 10
        self.play_line_y = 0
        
        self.lookahead_time = 5.0
        self.lookbehind_time = 2.0
        
        self.note_gap = 0.02
        
        self.midi_out_ports: List[rtmidi.MidiOut] = []
        self.midi_in_ports: List[rtmidi.MidiIn] = []
        self.midi_lighting_port: Optional[rtmidi.MidiOut] = None
        self.pressed_keys: Set[int] = set()
        
        self.note_index = 0
        
        self.channel_colors = [
            (100, 255, 100), (100, 200, 255), (255, 200, 100), (255, 100, 255),
            (255, 255, 100), (150, 255, 150), (150, 150, 255), (255, 150, 150),
            (200, 100, 255), (100, 255, 200), (255, 150, 100), (200, 255, 100),
            (100, 150, 255), (255, 100, 150), (150, 255, 255), (255, 200, 200),
        ]
        
        self.colors = {
            'background': (20, 20, 30),
            'white_key': (240, 240, 240),
            'black_key': (40, 40, 40),
            'white_key_pressed': (100, 200, 255),
            'black_key_pressed': (50, 150, 255),
            'note_default': (100, 255, 100),
            'note_learning': (255, 200, 50),
            'note_waiting': (255, 100, 100),
            'note_played': (100, 100, 100),
            'text': (255, 255, 255),
            'play_line': (255, 0, 0)
        }
        
        self.font = pygame.font.Font(None, 36)
        self.small_font = pygame.font.Font(None, 24)
        
        self.min_note = 21
        self.max_note = 108
        self.visible_notes_range = (21, 108)
        
        self.channel_menu = None
        self.lighting_menu = None
        self.device_menu = None  # Новое меню
        
        # Сначала показываем меню выбора устройств
        self.show_device_menu()
        
        self.calculate_keyboard_layout()
    
    def show_device_menu(self):
        """Показать меню выбора MIDI устройств"""
        self.device_menu = MIDIDeviceMenu(self.screen, self.font, self.small_font)
        self.device_menu.open()
        
        # Ждём выбора устройств
        clock = pygame.time.Clock()
        while self.device_menu.active:
            clock.tick(60)
            
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                
                self.device_menu.handle_event(event)
            
            self.screen.fill(self.colors['background'])
            self.device_menu.draw()
            pygame.display.flip()
        
        # Применяем выбор
        if self.device_menu.result:
            self.init_midi_from_selection(self.device_menu.result)
        else:
            print("MIDI устройства не выбраны")
    
    def init_midi_from_selection(self, selection: dict):
        """Инициализация MIDI из выбора пользователя"""
        try:
            # Инициализация выходов
            for idx in selection['outputs']:
                midi_out = rtmidi.MidiOut()
                ports = midi_out.get_ports()
                if idx < len(ports):
                    midi_out.open_port(idx)
                    self.midi_out_ports.append(midi_out)
                    print(f"Открыт MIDI выход: {ports[idx]}")
            
            # Инициализация входов
            for idx in selection['inputs']:
                midi_in = rtmidi.MidiIn()
                ports = midi_in.get_ports()
                if idx < len(ports):
                    midi_in.open_port(idx)
                    midi_in.set_callback(self.midi_input_callback)
                    midi_in.ignore_types(False, False, False)
                    self.midi_in_ports.append(midi_in)
                    print(f"Открыт MIDI вход: {ports[idx]}")
            
            # Инициализация подсветки
            lighting_idx = selection['lighting']
            if lighting_idx >= 0:
                self.midi_lighting_port = rtmidi.MidiOut()
                ports = rtmidi.MidiOut().get_ports()
                if lighting_idx < len(ports):
                    self.midi_lighting_port.open_port(lighting_idx)
                    print(f"Открыт MIDI выход подсветки: {ports[lighting_idx]}")
                    self.lighting_settings.enabled = True
            
            if not self.midi_out_ports:
                print("MIDI выходы не выбраны")
            if not self.midi_in_ports:
                print("MIDI входы не выбраны")
                
        except Exception as e:
            print(f"!Ошибка инициализации MIDI: {e}")
    
    def send_lighting_note_on(self, note_pitch: int, channel: int = 0):
        """Отправить note on на устройство подсветки"""
        if not self.midi_lighting_port or not self.lighting_settings.enabled:
            return
        
        if note_pitch in self.lit_notes:
            old_channel = self.lit_notes[note_pitch]
            if self.lighting_settings.use_all_channels:
                self.midi_lighting_port.send_message([0x80 + old_channel, note_pitch, 0])
            else:
                self.midi_lighting_port.send_message([0x80 + self.lighting_settings.channel, note_pitch, 0])
        
        if self.lighting_settings.use_all_channels:
            self.midi_lighting_port.send_message([0x90 + channel, note_pitch, 1])
        else:
            self.midi_lighting_port.send_message([0x90 + self.lighting_settings.channel, note_pitch, 1])
        
        self.lit_notes[note_pitch] = channel
    
    def send_lighting_note_off(self, note_pitch: int):
        """Отправить note off на устройство подсветки"""
        if not self.midi_lighting_port or not self.lighting_settings.enabled:
            return
        
        if note_pitch not in self.lit_notes:
            return
        
        channel = self.lit_notes[note_pitch]
        
        if self.lighting_settings.use_all_channels:
            self.midi_lighting_port.send_message([0x80 + channel, note_pitch, 0])
        else:
            self.midi_lighting_port.send_message([0x80 + self.lighting_settings.channel, note_pitch, 0])
        
        del self.lit_notes[note_pitch]
    
    def setup_lighting_programs(self):
        if not self.midi_lighting_port or not self.lighting_settings.enabled:
            return
        
        if self.lighting_settings.use_all_channels:
            for channel, settings in self.channel_settings.items():
                self.midi_lighting_port.send_message([0xC0 + channel, settings.program])
        else:
            self.midi_lighting_port.send_message(
                [0xC0 + self.lighting_settings.channel, self.lighting_settings.program]
            )
    
    def clear_all_lighting(self):
        """Отключить всю подсветку"""
        if not self.midi_lighting_port:
            return
        
        for note_pitch, channel in list(self.lit_notes.items()):
            if self.lighting_settings.use_all_channels:
                self.midi_lighting_port.send_message([0x80 + channel, note_pitch, 0])
            else:
                self.midi_lighting_port.send_message([0x80 + self.lighting_settings.channel, note_pitch, 0])
        
        self.lit_notes.clear()
    
    def midi_input_callback(self, event, data=None):
        message, deltatime = event
        
        if len(message) >= 3:
            status = message[0]
            note = message[1]
            velocity = message[2]
            
            if status >= 0x90 and status <= 0x9F and velocity > 0:
                was_pressed = note in self.pressed_keys
                self.pressed_keys.add(note)
                
                if note in self.waiting_notes:
                    self.send_lighting_note_off(note)
                
                if not (self.learning_mode and note in self.waiting_notes) and not was_pressed:
                    for midi_out in self.midi_out_ports:
                        midi_out.send_message([status, note, velocity])
                    
            elif (status >= 0x80 and status <= 0x8F) or \
                 (status >= 0x90 and status <= 0x9F and velocity == 0):
                self.pressed_keys.discard(note)
                for midi_out in self.midi_out_ports:
                    midi_out.send_message([status, note, 0])
    
    def send_midi_message(self, message):
        for midi_out in self.midi_out_ports:
            midi_out.send_message(message)
    
    def setup_channel_programs(self):
        if not self.midi_out_ports:
            return
        
        for channel, settings in self.channel_settings.items():
            if settings.playback:
                self.send_midi_message([0xC0 + channel, settings.program])
    
    def calculate_keyboard_layout(self):
        visible_min = self.min_note
        visible_max = self.max_note
        
        if self.channel_settings and self.notes:
            visible_channels = [ch for ch, settings in self.channel_settings.items() 
                              if settings.visible]
            if visible_channels:
                visible_notes = [n for n in self.notes if n.channel in visible_channels]
                if visible_notes:
                    visible_min = max(21, min(n.pitch for n in visible_notes) - 3)
                    visible_max = min(108, max(n.pitch for n in visible_notes) + 3)
        
        self.visible_notes_range = (visible_min, visible_max)
        
        white_key_count = sum(1 for n in range(visible_min, visible_max + 1) 
                             if (n % 12) not in [1, 3, 6, 8, 10])
        
        self.keyboard_height = max(100, int(self.height * 0.2))
        self.keyboard_y = self.height - self.keyboard_height
        
        if white_key_count > 0:
            self.white_key_width = max(20, self.width // white_key_count)
        else:
            self.white_key_width = 40
            
        self.black_key_width = max(12, int(self.white_key_width * 0.6))
        self.black_key_height = max(60, int(self.keyboard_height * 0.66))
        
        self.play_line_y = self.keyboard_y - self.play_line_offset
        
        pb_width = self.width - 2 * self.progress_bar_margin
        pb_y = self.progress_bar_margin
        self.progress_bar = ProgressBar(
            self.progress_bar_margin, pb_y,
            pb_width, self.progress_bar_height
        )
        
        self.adjust_lookahead()
    
    def resize_window(self, width, height):
        self.width = width
        self.height = height
        self.calculate_keyboard_layout()
        if self.channel_menu:
            self.channel_menu.setup_ui()
        if self.lighting_menu:
            self.lighting_menu.setup_ui()
        if self.device_menu:
            self.device_menu.setup_ui()
    
    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        
        if self.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            info = pygame.display.Info()
            self.width = info.current_w
            self.height = info.current_h
            print("Полноэкранный режим включен")
        else:
            self.screen = pygame.display.set_mode((self.width, self.height), pygame.RESIZABLE)
            print("Оконный режим")
        
        self.calculate_keyboard_layout()
        if self.channel_menu:
            self.channel_menu.screen = self.screen
            self.channel_menu.setup_ui()
        if self.lighting_menu:
            self.lighting_menu.screen = self.screen
            self.lighting_menu.setup_ui()
        if self.device_menu:
            self.device_menu.screen = self.screen
            self.device_menu.setup_ui()
    
    def add_note_gaps(self):
        """Добавить зазоры между последовательными нотами одного pitch"""
        notes_by_pitch = defaultdict(list)
        
        for note in self.notes:
            notes_by_pitch[note.pitch].append(note)
        
        for pitch, pitch_notes in notes_by_pitch.items():
            pitch_notes.sort(key=lambda n: n.start_time)
            
            for i in range(len(pitch_notes) - 1):
                current_note = pitch_notes[i]
                next_note = pitch_notes[i + 1]
                
                if abs(next_note.start_time - current_note.end_time) < 0.001:
                    current_note.end_time -= self.note_gap / 2
                    next_note.start_time += self.note_gap / 2
                    
                    if current_note.end_time <= current_note.start_time:
                        current_note.end_time = current_note.start_time + 0.01
    
    def load_midi(self, filename: str):
        try:
            print(f"\nЗагрузка MIDI файла: {filename}")
            self.midi_file = MidiFile(filename)
            self.notes = []
            self.current_time = 0.0
            self.note_index = 0
            self.channel_settings = {}
            
            tempo = 500000
            ticks_per_beat = self.midi_file.ticks_per_beat
            
            for track_idx, track in enumerate(self.midi_file.tracks):
                current_time = 0.0
                active_notes_dict: Dict[tuple, tuple] = {}
                
                for msg in track:
                    current_time += mido.tick2second(msg.time, ticks_per_beat, tempo)
                    
                    if msg.type == 'set_tempo':
                        tempo = msg.tempo
                    
                    elif msg.type == 'program_change':
                        if msg.channel not in self.channel_settings:
                            self.channel_settings[msg.channel] = ChannelSettings()
                        self.channel_settings[msg.channel].program = msg.program
                    
                    elif msg.type == 'note_on' and msg.velocity > 0:
                        key = (msg.note, msg.channel)
                        active_notes_dict[key] = (current_time, msg.velocity)
                    
                    elif msg.type == 'note_off' or \
                         (msg.type == 'note_on' and msg.velocity == 0):
                        key = (msg.note, msg.channel)
                        if key in active_notes_dict:
                            start_time, velocity = active_notes_dict[key]
                            note = Note(
                                pitch=msg.note,
                                start_time=start_time,
                                end_time=current_time,
                                velocity=velocity,
                                channel=msg.channel
                            )
                            self.notes.append(note)
                            del active_notes_dict[key]
            
            self.notes.sort(key=lambda n: n.start_time)
            
            self.add_note_gaps()
            
            self.total_time = max(n.end_time for n in self.notes) if self.notes else 0
            
            channels_used = set(n.channel for n in self.notes)
            for channel in channels_used:
                if channel not in self.channel_settings:
                    self.channel_settings[channel] = ChannelSettings()
            
            print(f"Загружено {len(self.notes)} нот")
            print(f"Длительность: {self.total_time:.2f} секунд")
            print(f"Используемые каналы: {sorted(channels_used)}")
            
            self.channel_menu = ChannelMenu(self.screen, self.font, self.small_font, 
                                           self.channel_settings, self.channel_colors)
            self.lighting_menu = LightingMenu(self.screen, self.font, self.small_font,
                                             self.lighting_settings)
            
            if self.notes:
                min_pitch = min(n.pitch for n in self.notes)
                max_pitch = max(n.pitch for n in self.notes)
                self.min_note = max(21, min_pitch - 3)
                self.max_note = min(108, max_pitch + 3)
                
                self.calculate_keyboard_layout()
            
            self.adjust_lookahead()
            
        except Exception as e:
            print(f"!Ошибка загрузки MIDI файла: {e}")
            import traceback
            traceback.print_exc()
    
    def adjust_lookahead(self):
        visible_height = self.keyboard_y - (self.progress_bar_height + 2 * self.progress_bar_margin) - 20
        self.lookahead_time = visible_height / self.scroll_speed + 1.0
    
    def seek_to_time(self, time_seconds):
        self.current_time = max(0.0, min(self.total_time, time_seconds))
        
        self.stop_all_notes()
        self.clear_all_lighting()
        self.active_notes.clear()
        self.waiting_notes.clear()
        
        for note in self.notes:
            note.active = False
            note.played = False
            note.triggered = False
        
        self.note_index = 0
        for i, note in enumerate(self.notes):
            if note.start_time >= self.current_time:
                self.note_index = i
                break
        
        print(f"Перемотка на {self.current_time:.2f}s")
    
    def play(self):
        if not self.notes:
            print("Нет загруженного MIDI файла!")
            return
        
        self.setup_channel_programs()
        self.setup_lighting_programs()
        
        self.playing = True
        self.paused = False
        self.last_update = time.time()
        
        self.learning_channels = set(ch for ch, settings in self.channel_settings.items() 
                                     if settings.learning)
        self.learning_mode = len(self.learning_channels) > 0
        
        if self.learning_mode:
            print(f"Режим обучения для каналов: {sorted(self.learning_channels)}")
        
        print("Воспроизведение начато")
    
    def pause(self):
        self.paused = not self.paused
        if not self.paused:
            self.last_update = time.time()
            print("Воспроизведение продолжено")
        else:
            print("Пауза")
    
    def stop(self):
        self.playing = False
        self.paused = False
        self.current_time = 0.0
        self.note_index = 0
        self.active_notes.clear()
        self.waiting_notes.clear()
        self.stop_all_notes()
        self.clear_all_lighting()
        
        for note in self.notes:
            note.active = False
            note.played = False
            note.triggered = False
        
        print("Воспроизведение остановлено")
    
    def stop_all_notes(self):
        for note in range(128):
            for channel in range(16):
                self.send_midi_message([0x80 + channel, note, 0])
    
    def update(self, dt: float):
        if not self.playing or self.paused:
            return
        
        if self.learning_mode and self.waiting_notes:
            for note_pitch in self.waiting_notes:
                if note_pitch not in self.lit_notes:
                    note_channel = 0
                    if note_pitch in self.active_notes:
                        for note in self.active_notes[note_pitch]:
                            note_channel = note.channel
                            break
                    
                    self.send_lighting_note_on(note_pitch, note_channel)
            
            waiting_notes_triggered = set()
            for note_pitch in self.waiting_notes:
                if note_pitch in self.pressed_keys:
                    if note_pitch in self.active_notes:
                        for note in self.active_notes[note_pitch]:
                            if not note.triggered:
                                settings = self.channel_settings.get(note.channel)
                                if not note.played and settings and settings.playback:
                                    self.send_midi_message([0x90 + note.channel, note.pitch, note.velocity])
                                    note.played = True
                                    note.triggered = True
                                waiting_notes_triggered.add(note_pitch)
            
            self.waiting_notes -= waiting_notes_triggered
            
            if self.waiting_notes:
                return
        
        self.current_time += dt
        
        if self.total_time > 0:
            self.progress_bar.set_progress(self.current_time / self.total_time)
        
        visible_min, visible_max = self.visible_notes_range
        
        for note in self.notes:
            settings = self.channel_settings.get(note.channel)
            if settings and not settings.visible:
                continue
            
            if note.pitch < visible_min or note.pitch > visible_max:
                continue
            
            if note.end_time < self.current_time - self.lookbehind_time:
                continue
            if note.start_time > self.current_time + self.lookahead_time:
                continue
            
            time_to_start = note.start_time - self.current_time
            time_to_end = note.end_time - self.current_time
            
            note.y_start_position = self.play_line_y - (time_to_start * self.scroll_speed)
            note.y_end_position = self.play_line_y - (time_to_end * self.scroll_speed)
        
        while self.note_index < len(self.notes):
            note = self.notes[self.note_index]
            
            if note.start_time > self.current_time:
                break
            
            if not note.active:
                settings = self.channel_settings.get(note.channel)
                
                if settings and not settings.visible:
                    note.active = True
                    self.note_index += 1
                    continue
                
                if settings and settings.learning:
                    self.waiting_notes.add(note.pitch)
                    if note.pitch not in self.active_notes:
                        self.active_notes[note.pitch] = []
                    self.active_notes[note.pitch].append(note)
                    note.active = True
                elif settings and settings.playback:
                    self.play_note(note)
                    note.active = True
                else:
                    note.active = True
            
            self.note_index += 1
        
        notes_to_stop = []
        for pitch, note_list in list(self.active_notes.items()):
            for note in note_list[:]:
                if note.end_time <= self.current_time:
                    notes_to_stop.append((pitch, note))
        
        for pitch, note in notes_to_stop:
            self.stop_note(note)
            if pitch not in self.waiting_notes:
                self.send_lighting_note_off(pitch)
            
            self.active_notes[pitch].remove(note)
            if not self.active_notes[pitch]:
                del self.active_notes[pitch]
            
            note.triggered = False
        
        if self.notes and self.current_time > self.total_time:
            print("Композиция завершена")
            self.stop()
    
    def play_note(self, note: Note):
        self.send_midi_message([0x90 + note.channel, note.pitch, note.velocity])
        if note.pitch not in self.active_notes:
            self.active_notes[note.pitch] = []
        self.active_notes[note.pitch].append(note)
        note.played = True
    
    def stop_note(self, note: Note):
        self.send_midi_message([0x80 + note.channel, note.pitch, 0])
    
    def get_key_position(self, note: int) -> tuple:
        visible_min, visible_max = self.visible_notes_range
        
        note_in_octave = note % 12
        is_black = note_in_octave in [1, 3, 6, 8, 10]
        
        white_keys_before = 0
        for n in range(visible_min, note):
            if (n % 12) not in [1, 3, 6, 8, 10]:
                white_keys_before += 1
        
        if is_black:
            x = white_keys_before * self.white_key_width - self.black_key_width // 2
            width = self.black_key_width
            height = self.black_key_height
        else:
            x = white_keys_before * self.white_key_width
            width = self.white_key_width
            height = self.keyboard_height
        
        return (x, width, height, is_black)
    
    def draw_keyboard(self):
        visible_min, visible_max = self.visible_notes_range
        
        for note in range(visible_min, visible_max + 1):
            note_in_octave = note % 12
            if note_in_octave not in [1, 3, 6, 8, 10]:
                x, width, height, _ = self.get_key_position(note)
                
                is_pressed = (note in self.active_notes or note in self.pressed_keys)
                color = self.colors['white_key_pressed'] if is_pressed else self.colors['white_key']
                
                pygame.draw.rect(self.screen, color, (x, self.keyboard_y, width, height))
                pygame.draw.rect(self.screen, (0, 0, 0), (x, self.keyboard_y, width, height), 2)
        
        for note in range(visible_min, visible_max + 1):
            note_in_octave = note % 12
            if note_in_octave in [1, 3, 6, 8, 10]:
                x, width, height, _ = self.get_key_position(note)
                
                is_pressed = (note in self.active_notes or note in self.pressed_keys)
                color = self.colors['black_key_pressed'] if is_pressed else self.colors['black_key']
                
                pygame.draw.rect(self.screen, color, (x, self.keyboard_y, width, height))
    
    def draw_play_line(self):
        pygame.draw.line(self.screen, self.colors['play_line'],
                        (0, self.play_line_y), (self.width, self.play_line_y), 3)
    
    def get_note_color(self, note: Note) -> tuple:
        settings = self.channel_settings.get(note.channel)
        
        if note.pitch in self.waiting_notes:
            return self.colors['note_waiting']
        elif settings and settings.learning and not note.played:
            return self.colors['note_learning']
        elif note.played or note.y_start_position > self.play_line_y:
            return self.colors['note_played']
        else:
            return self.channel_colors[note.channel % len(self.channel_colors)]
    
    def draw_notes(self):
        visible_start_time = self.current_time - self.lookbehind_time
        visible_end_time = self.current_time + self.lookahead_time
        visible_min, visible_max = self.visible_notes_range
        
        max_y_for_notes = self.progress_bar_height + 2 * self.progress_bar_margin
        
        white_notes = []
        black_notes = []
        learning_white_notes = []
        learning_black_notes = []
        
        for note in self.notes:
            settings = self.channel_settings.get(note.channel)
            if settings and not settings.visible:
                continue
            
            if note.pitch < visible_min or note.pitch > visible_max:
                continue
            
            if note.end_time < visible_start_time or note.start_time > visible_end_time:
                continue
            
            if note.y_end_position > self.height or note.y_start_position < max_y_for_notes:
                continue
            
            note_in_octave = note.pitch % 12
            is_black = note_in_octave in [1, 3, 6, 8, 10]
            
            if settings and settings.learning:
                if is_black:
                    learning_black_notes.append(note)
                else:
                    learning_white_notes.append(note)
            else:
                if is_black:
                    black_notes.append(note)
                else:
                    white_notes.append(note)
        
        for note in white_notes:
            self._draw_single_note(note, max_y_for_notes)
        
        for note in black_notes:
            self._draw_single_note(note, max_y_for_notes)
        
        for note in learning_white_notes:
            self._draw_single_note(note, max_y_for_notes)
        
        for note in learning_black_notes:
            self._draw_single_note(note, max_y_for_notes)
    
    def _draw_single_note(self, note: Note, max_y_for_notes: float):
        x, width, height, is_black = self.get_key_position(note.pitch)
        
        note_visual_height = note.y_start_position - note.y_end_position
        if note_visual_height < 1:
            note_visual_height = 1
        
        note_y = max(note.y_end_position, max_y_for_notes)
        
        if note.y_end_position < max_y_for_notes:
            note_visual_height -= (max_y_for_notes - note.y_end_position)
        
        if note_visual_height < 1:
            return
        
        color = self.get_note_color(note)
        
        pygame.draw.rect(self.screen, color, (x + 2, note_y, width - 4, note_visual_height))
        border_color = (0, 0, 0) if not note.played else (60, 60, 60)
        pygame.draw.rect(self.screen, border_color, (x + 2, note_y, width - 4, note_visual_height), 1)
    
    def draw_ui(self):
        ui_y = self.progress_bar_height + 2 * self.progress_bar_margin + 10
        
        if self.playing:
            status = "Playing" if not self.paused else "Paused"
        else:
            status = "Stopped"
        status_surface = self.small_font.render(status, True, self.colors['text'])
        self.screen.blit(status_surface, (10, ui_y))
        ui_y += 30
        
        speed_text = f"Speed: {self.scroll_speed} px/s"
        speed_surface = self.small_font.render(speed_text, True, self.colors['text'])
        self.screen.blit(speed_surface, (10, ui_y))
        ui_y += 30
        
        if self.learning_channels:
            learning_text = f"Learning: Ch{sorted(self.learning_channels)}"
            learning_surface = self.small_font.render(learning_text, True, self.colors['note_learning'])
            self.screen.blit(learning_surface, (10, ui_y))
            ui_y += 30
            
            if self.waiting_notes:
                note_names = [self.get_note_name(n) for n in sorted(self.waiting_notes)]
                waiting_text = f"Waiting: {', '.join(note_names)}"
                waiting_surface = self.small_font.render(waiting_text, True, self.colors['note_waiting'])
                self.screen.blit(waiting_surface, (10, ui_y))
        
        if self.lighting_settings.enabled:
            light_text = "Lighting: ON"
            light_surface = self.small_font.render(light_text, True, (255, 255, 100))
            self.screen.blit(light_surface, (10, ui_y))
        
        help_text = [
            "SPACE: Play/Pause",
            "S: Stop | R: Restart",
            "←→: Seek ±10s",
            "+/-: Speed",
            "M: Channels",
            "L: Lighting",
            "D: Devices",  # Новая клавиша
            "F: Fullscreen"
        ]
        
        help_y = self.progress_bar_height + 2 * self.progress_bar_margin + 10
        for text in help_text:
            surface = self.small_font.render(text, True, self.colors['text'])
            self.screen.blit(surface, (self.width - 200, help_y))
            help_y += 25
    
    def get_note_name(self, pitch: int) -> str:
        note_names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
        octave = (pitch // 12) - 1
        note = note_names[pitch % 12]
        return f"{note}{octave}"
    
    def draw(self):
        self.screen.fill(self.colors['background'])
        
        self.draw_notes()
        self.draw_play_line()
        self.draw_keyboard()
        
        if self.progress_bar:
            self.progress_bar.draw(self.screen, self.current_time, self.total_time)
        
        self.draw_ui()
        
        if self.device_menu:
            self.device_menu.draw()
        if self.channel_menu:
            self.channel_menu.draw()
        if self.lighting_menu:
            self.lighting_menu.draw()
        
        pygame.display.flip()
    
    def run(self):
        clock = pygame.time.Clock()
        running = True
        
        print("\n" + "="*60)
        print("Synthesia Clone запущен!")
        print("="*60)
        
        while running:
            dt = clock.tick(60) / 1000.0
            
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    continue
                
                if event.type == pygame.VIDEORESIZE:
                    self.resize_window(event.w, event.h)
                    continue
                
                # Приоритет меню устройств
                if self.device_menu and self.device_menu.handle_event(event):
                    if not self.device_menu.active and self.device_menu.result:
                        # Закрываем старые устройства
                        for midi_out in self.midi_out_ports:
                            midi_out.close_port()
                        for midi_in in self.midi_in_ports:
                            midi_in.close_port()
                        if self.midi_lighting_port:
                            self.midi_lighting_port.close_port()
                        
                        self.midi_out_ports = []
                        self.midi_in_ports = []
                        self.midi_lighting_port = None
                        
                        # Открываем новые
                        self.init_midi_from_selection(self.device_menu.result)
                    continue
                
                if self.lighting_menu and self.lighting_menu.handle_event(event):
                    if not self.lighting_menu.active:
                        self.setup_lighting_programs()
                    continue
                
                if self.channel_menu and self.channel_menu.handle_event(event):
                    if not self.channel_menu.active:
                        self.calculate_keyboard_layout()
                        self.learning_channels = set(ch for ch, settings in self.channel_settings.items() 
                                                     if settings.learning)
                        self.learning_mode = len(self.learning_channels) > 0
                    continue
                
                if self.progress_bar and event.type in [pygame.MOUSEMOTION, 
                                                         pygame.MOUSEBUTTONDOWN, 
                                                         pygame.MOUSEBUTTONUP]:
                    new_progress = self.progress_bar.handle_event(event)
                    if new_progress is not None:
                        self.seek_to_time(new_progress * self.total_time)
                    continue
                
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE:
                        if self.playing:
                            self.pause()
                        else:
                            self.play()
                    
                    elif event.key == pygame.K_s:
                        self.stop()
                    
                    elif event.key == pygame.K_r:
                        self.stop()
                        self.play()
                    
                    elif event.key == pygame.K_f:
                        self.toggle_fullscreen()
                    
                    elif event.key == pygame.K_m:
                        if self.channel_menu:
                            self.channel_menu.open()
                    
                    elif event.key == pygame.K_l:
                        if self.lighting_menu:
                            self.lighting_menu.open()
                    
                    elif event.key == pygame.K_d:  # Новая клавиша для меню устройств
                        if self.device_menu:
                            self.device_menu.open()
                    
                    elif event.key == pygame.K_LEFT:
                        self.seek_to_time(self.current_time - 10)
                    
                    elif event.key == pygame.K_RIGHT:
                        self.seek_to_time(self.current_time + 10)
                    
                    elif event.key == pygame.K_PLUS or event.key == pygame.K_EQUALS:
                        self.scroll_speed = min(400, self.scroll_speed + 20)
                        self.adjust_lookahead()
                        print(f"Скорость: {self.scroll_speed}")
                    
                    elif event.key == pygame.K_MINUS:
                        self.scroll_speed = max(50, self.scroll_speed - 20)
                        self.adjust_lookahead()
                        print(f"Скорость: {self.scroll_speed}")
                    
                    elif event.key == pygame.K_ESCAPE:
                        if self.fullscreen:
                            self.toggle_fullscreen()
                        elif self.device_menu and self.device_menu.active:
                            self.device_menu.close()
                        elif self.lighting_menu and self.lighting_menu.active:
                            self.lighting_menu.close()
                            self.setup_lighting_programs()
                        elif self.channel_menu and self.channel_menu.active:
                            self.channel_menu.close()
                            self.calculate_keyboard_layout()
                            self.learning_channels = set(ch for ch, settings in self.channel_settings.items() 
                                                         if settings.learning)
                            self.learning_mode = len(self.learning_channels) > 0
            
            self.update(dt)
            self.draw()
        
        self.cleanup()
    
    def cleanup(self):
        print("\nЗавершение работы...")
        self.stop_all_notes()
        self.clear_all_lighting()
        
        for midi_out in self.midi_out_ports:
            midi_out.close_port()
        print(f"Закрыто MIDI выходов: {len(self.midi_out_ports)}")
        
        if self.midi_lighting_port:
            self.midi_lighting_port.close_port()
            print("Закрыт MIDI выход подсветки")
        
        for midi_in in self.midi_in_ports:
            midi_in.close_port()
        print(f"Закрыто MIDI входов: {len(self.midi_in_ports)}")
        
        pygame.quit()
        print("Программа завершена")

def main():
    print("="*60)
    print("SYNTHESIA CLONE")
    print("="*60)
    
    app = SynthesiaClone()
    
    if len(sys.argv) > 1:
        app.load_midi(sys.argv[1])
    else:
        print("\nИспользование: python synthesia_clone.py <midi_file.mid>")
        midi_file = input("Введите путь к MIDI файлу (или Enter для пропуска): ").strip()
        if midi_file:
            app.load_midi(midi_file)
    
    app.run()

if __name__ == "__main__":
    main()