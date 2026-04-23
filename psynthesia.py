import pygame
import mido
from mido import MidiFile, Message
import rtmidi
from collections import defaultdict
import sys
from dataclasses import dataclass
from typing import List, Set, Dict, Optional
import time
import os
import json
from pathlib import Path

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
    color: tuple = (100, 255, 100)

@dataclass
class LightingSettings:
    """Настройки подсветки"""
    enabled: bool = False
    use_all_channels: bool = True
    channel: int = 0
    program: int = 0

class ColorPicker:
    """Простой выбор цвета из палитры"""
    def __init__(self, x, y, size=30):
        self.rect = pygame.Rect(x, y, size, size)
        self.size = size
        self.active = False
        self.current_color = (100, 255, 100)
        
        self.palette = [
            (255, 100, 100), (255, 150, 100), (255, 200, 100), (255, 255, 100),
            (200, 255, 100), (100, 255, 100), (100, 255, 200), (100, 255, 255),
            (100, 200, 255), (100, 100, 255), (150, 100, 255), (200, 100, 255),
            (255, 100, 255), (255, 100, 200), (255, 255, 255), (150, 150, 150),
        ]
        
        self.palette_rect = None
        self.palette_buttons = []
    
    def open_palette(self, offset=(0, 0)):
        """Открыть палитру цветов"""
        self.active = True
        
        cols = 4
        rows = 4
        button_size = 25
        padding = 5
        
        palette_width = cols * (button_size + padding) + padding
        palette_height = rows * (button_size + padding) + padding
        
        palette_x = self.rect.right + 10
        palette_y = self.rect.y
        
        self.palette_rect = pygame.Rect(palette_x, palette_y, palette_width, palette_height)
        
        self.palette_buttons = []
        for i, color in enumerate(self.palette):
            col = i % cols
            row = i // cols
            
            btn_x = palette_x + padding + col * (button_size + padding)
            btn_y = palette_y + padding + row * (button_size + padding)
            
            self.palette_buttons.append({
                'rect': pygame.Rect(btn_x, btn_y, button_size, button_size),
                'color': color
            })
    
    def close_palette(self):
        """Закрыть палитру"""
        self.active = False
        self.palette_rect = None
        self.palette_buttons = []
    
    def handle_event(self, event, offset=(0, 0)):
        """Обработка событий"""
        adjusted_rect = self.rect.move(offset[0], offset[1])
        
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if adjusted_rect.collidepoint(event.pos):
                if not self.active:
                    self.open_palette(offset)
                else:
                    self.close_palette()
                return True
            
            if self.active and self.palette_rect:
                adjusted_palette = self.palette_rect.move(offset[0], offset[1])
                
                if adjusted_palette.collidepoint(event.pos):
                    for btn in self.palette_buttons:
                        adjusted_btn = btn['rect'].move(offset[0], offset[1])
                        if adjusted_btn.collidepoint(event.pos):
                            self.current_color = btn['color']
                            self.close_palette()
                            return True
                else:
                    self.close_palette()
                    return True
        
        return False
    
    def draw(self, surface, offset=(0, 0)):
        """Отрисовка выбора цвета"""
        adjusted_rect = self.rect.move(offset[0], offset[1])
        
        pygame.draw.rect(surface, self.current_color, adjusted_rect)
        pygame.draw.rect(surface, (255, 255, 255), adjusted_rect, 2)
        
        if self.active and self.palette_rect:
            adjusted_palette = self.palette_rect.move(offset[0], offset[1])
            
            pygame.draw.rect(surface, (40, 40, 50), adjusted_palette)
            pygame.draw.rect(surface, (200, 200, 200), adjusted_palette, 2)
            
            for btn in self.palette_buttons:
                adjusted_btn = btn['rect'].move(offset[0], offset[1])
                pygame.draw.rect(surface, btn['color'], adjusted_btn)
                pygame.draw.rect(surface, (255, 255, 255), adjusted_btn, 1)

class ScrollBar:
    """Вертикальная полоса прокрутки"""
    def __init__(self, x, y, width, height):
        self.rect = pygame.Rect(x, y, width, height)
        self.handle_rect = pygame.Rect(x, y, width, 50)
        self.dragging = False
        self.scroll_position = 0.0
        self.handle_color = (100, 100, 120)
        self.handle_hover_color = (120, 120, 140)
        self.track_color = (50, 50, 60)
        self.hovered = False
    
    def update_handle_size(self, content_height, visible_height):
        """Обновить размер ручки на основе соотношения контента"""
        if content_height <= visible_height:
            self.handle_rect.height = self.rect.height
        else:
            ratio = visible_height / content_height
            self.handle_rect.height = max(30, int(self.rect.height * ratio))
    
    def update_handle_position(self):
        """Обновить позицию ручки на основе scroll_position"""
        max_y = self.rect.height - self.handle_rect.height
        self.handle_rect.y = self.rect.y + int(self.scroll_position * max_y)
    
    def handle_event(self, event, offset=(0, 0)):
        """Обработка событий"""
        adjusted_handle = self.handle_rect.move(offset[0], offset[1])
        adjusted_track = self.rect.move(offset[0], offset[1])
        
        if event.type == pygame.MOUSEMOTION:
            self.hovered = adjusted_handle.collidepoint(event.pos)
            
            if self.dragging:
                rel_y = event.pos[1] - adjusted_track.y - offset[1]
                max_scroll = self.rect.height - self.handle_rect.height
                if max_scroll > 0:
                    self.scroll_position = max(0.0, min(1.0, rel_y / max_scroll))
                    self.update_handle_position()
                return True
        
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if adjusted_handle.collidepoint(event.pos):
                self.dragging = True
                return True
            elif adjusted_track.collidepoint(event.pos):
                # Клик по треку - прыжок к позиции
                rel_y = event.pos[1] - adjusted_track.y - offset[1]
                max_scroll = self.rect.height - self.handle_rect.height
                if max_scroll > 0:
                    self.scroll_position = max(0.0, min(1.0, rel_y / max_scroll))
                    self.update_handle_position()
                return True
        
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.dragging:
                self.dragging = False
                return True
        
        return False
    
    def draw(self, surface, offset=(0, 0)):
        """Отрисовка полосы прокрутки"""
        adjusted_track = self.rect.move(offset[0], offset[1])
        adjusted_handle = self.handle_rect.move(offset[0], offset[1])
        
        # Рисуем трек
        pygame.draw.rect(surface, self.track_color, adjusted_track)
        pygame.draw.rect(surface, (80, 80, 90), adjusted_track, 1)
        
        # Рисуем ручку
        color = self.handle_hover_color if self.hovered or self.dragging else self.handle_color
        pygame.draw.rect(surface, color, adjusted_handle)
        pygame.draw.rect(surface, (150, 150, 170), adjusted_handle, 1)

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

class MIDIFileMenu:
    """Меню выбора MIDI файлов"""
    def __init__(self, screen, font, small_font, midi_folder="./midi"):
        self.screen = screen
        self.font = font
        self.small_font = small_font
        self.midi_folder = midi_folder
        self.active = False
        
        self.menu_rect = None
        self.content_rect = None
        self.scroll_offset = 0
        self.max_scroll = 0
        
        self.midi_files = []  # [(relative_path, full_path), ...]
        self.file_buttons = []
        
        self.close_button = None
        self.scrollbar = None
        
        self.selected_file = None
        
        self.scan_midi_files()
        self.setup_ui()
    
    def scan_midi_files(self):
        """Рекурсивное сканирование MIDI файлов"""
        self.midi_files = []
        
        if not os.path.exists(self.midi_folder):
            print(f"Папка {self.midi_folder} не найдена")
            return
        
        for root, dirs, files in os.walk(self.midi_folder):
            for file in files:
                if file.lower().endswith(('.mid', '.midi')):
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, self.midi_folder)
                    self.midi_files.append((rel_path, full_path))
        
        self.midi_files.sort(key=lambda x: x[0].lower())
        print(f"Найдено {len(self.midi_files)} MIDI файлов")
    
    def setup_ui(self):
        """Настройка UI элементов"""
        width, height = self.screen.get_size()
        menu_width = min(800, width - 100)
        menu_height = min(700, height - 100)
        menu_x = (width - menu_width) // 2
        menu_y = (height - menu_height) // 2
        
        self.menu_rect = pygame.Rect(menu_x, menu_y, menu_width, menu_height)
        
        # Кнопка закрытия
        self.close_button = Button(
            menu_width - 170, menu_height - 60,
            150, 40, "Close", self.font,
            color=(150, 50, 50), hover_color=(200, 70, 70)
        )
        
        # Область контента (с учётом скроллбара)
        scrollbar_width = 20
        self.content_rect = pygame.Rect(
            10, 60, 
            menu_width - 30 - scrollbar_width, 
            menu_height - 130
        )
        
        # Скроллбар
        self.scrollbar = ScrollBar(
            menu_width - 30,
            60,
            scrollbar_width,
            menu_height - 130
        )
        
        # Создаём кнопки для файлов
        self.create_file_buttons()
    
    def create_file_buttons(self):
        """Создание кнопок для файлов"""
        self.file_buttons = []
        y = 10
        button_height = 35
        
        for rel_path, full_path in self.midi_files:
            # Укорачиваем имя если слишком длинное
            display_name = rel_path if len(rel_path) < 70 else "..." + rel_path[-67:]
            
            button = Button(
                10, y, 
                self.content_rect.width - 20, 
                button_height,
                display_name, 
                self.small_font,
                color=(60, 60, 80),
                hover_color=(80, 80, 120)
            )
            self.file_buttons.append((button, full_path, rel_path))
            y += button_height + 5
        
        # Вычисляем максимальный скролл
        content_height = len(self.file_buttons) * (button_height + 5) + 20
        self.max_scroll = max(0, content_height - self.content_rect.height)
        
        # Обновляем размер ручки скроллбара
        if self.scrollbar:
            self.scrollbar.update_handle_size(content_height, self.content_rect.height)
            self.scrollbar.update_handle_position()
    
    def open(self):
        """Открыть меню"""
        self.active = True
        self.selected_file = None
        self.scan_midi_files()
        self.setup_ui()
    
    def close(self):
        """Закрыть меню"""
        self.active = False
    
    def handle_event(self, event):
        """Обработка событий меню"""
        if not self.active:
            return False
        
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close()
            return True
        
        offset = (self.menu_rect.x, self.menu_rect.y)
        
        # Кнопка закрытия
        if self.close_button.handle_event(event, offset=offset):
            self.close()
            return True
        
        # Скроллбар
        if self.scrollbar.handle_event(event, offset=offset):
            self.scroll_offset = int(self.scrollbar.scroll_position * self.max_scroll)
            return True
        
        # Скролл колесом мыши
        if event.type == pygame.MOUSEWHEEL:
            if self.menu_rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_offset = max(0, min(self.max_scroll, 
                                               self.scroll_offset - event.y * 30))
                # Обновляем позицию скроллбара
                if self.max_scroll > 0:
                    self.scrollbar.scroll_position = self.scroll_offset / self.max_scroll
                    self.scrollbar.update_handle_position()
                return True
        
        # Кнопки файлов
        content_offset = (
            self.menu_rect.x + self.content_rect.x,
            self.menu_rect.y + self.content_rect.y - self.scroll_offset
        )
        
        for button, full_path, rel_path in self.file_buttons:
            if button.handle_event(event, offset=content_offset):
                self.selected_file = full_path
                print(f"Выбран файл: {rel_path}")
                self.close()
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
        title = self.font.render("Select MIDI File", True, (255, 255, 255))
        title_rect = title.get_rect(centerx=self.menu_rect.centerx, 
                                    y=self.menu_rect.y + 15)
        self.screen.blit(title, title_rect)
        
        # Информация о количестве файлов
        info_text = f"Found {len(self.midi_files)} MIDI files"
        info_surface = self.small_font.render(info_text, True, (150, 150, 150))
        info_rect = info_surface.get_rect(centerx=self.menu_rect.centerx, 
                                         y=self.menu_rect.y + 40)
        self.screen.blit(info_surface, info_rect)
        
        # Создаём surface для контента
        content_height = len(self.file_buttons) * 40 + 20
        content_surface = pygame.Surface((self.content_rect.width, content_height))
        content_surface.fill((30, 30, 40))
        
        # Рисуем кнопки файлов
        if self.midi_files:
            for button, full_path, rel_path in self.file_buttons:
                button.draw(content_surface)
        else:
            no_files = self.font.render("No MIDI files found in ./midi folder", 
                                       True, (150, 150, 150))
            no_files_rect = no_files.get_rect(
                center=(self.content_rect.width // 2, self.content_rect.height // 2)
            )
            content_surface.blit(no_files, no_files_rect)
        
        # Отображаем видимую область контента
        visible_area = pygame.Rect(
            0, self.scroll_offset, 
            self.content_rect.width, 
            self.content_rect.height
        )
        
        self.screen.blit(
            content_surface, 
            (self.menu_rect.x + self.content_rect.x, 
             self.menu_rect.y + self.content_rect.y),
            visible_area
        )
        
        # Рисуем скроллбар
        if self.max_scroll > 0:
            self.scrollbar.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        
        # Кнопка закрытия
        self.close_button.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        
        # Подсказка
        hint = self.small_font.render(
            "Scroll with mouse wheel or scrollbar | ESC to cancel", 
            True, (150, 150, 150)
        )
        hint_rect = hint.get_rect(
            centerx=self.menu_rect.centerx,
            bottom=self.menu_rect.bottom - 15
        )
        self.screen.blit(hint, hint_rect)

class MIDIDeviceMenu:
    """Меню выбора MIDI устройств"""
    def __init__(self, screen, font, small_font, preselected_outputs=None, 
                 preselected_inputs=None, preselected_lighting=None):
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
        
        # Используем предвыбранные устройства если они есть
        self.selected_outputs = set(preselected_outputs) if preselected_outputs else set()
        self.selected_inputs = set(preselected_inputs) if preselected_inputs else set()
        self.selected_lighting = preselected_lighting if preselected_lighting is not None else -1
        
        # Чекбоксы
        self.output_checkboxes = []
        self.input_checkboxes = []
        self.lighting_checkboxes = []
        
        # Кнопки
        self.close_button = None
        self.apply_button = None
        self.scrollbar = None
        
        self.result = None  # Результат выбора
        
        self.scan_devices()
        self.setup_ui()
    
    def scan_devices(self):
        """Сканирование доступных MIDI устройств"""
        temp_out = rtmidi.MidiOut()
        self.output_ports = temp_out.get_ports()
        temp_out.close_port() if hasattr(temp_out, 'close_port') else None
        
        temp_in = rtmidi.MidiIn()
        self.input_ports = temp_in.get_ports()
        temp_in.close_port() if hasattr(temp_in, 'close_port') else None
        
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
        
        scrollbar_width = 20
        self.content_rect = pygame.Rect(
            10, 60, 
            menu_width - 30 - scrollbar_width, 
            menu_height - 130
        )
        
        self.scrollbar = ScrollBar(
            menu_width - 30,
            60,
            scrollbar_width,
            menu_height - 130
        )
        
        self.create_checkboxes()
    
    def create_checkboxes(self):
        """Создание чекбоксов для устройств"""
        y = 20
        checkbox_size = 20
        
        # Заголовок "MIDI Outputs"
        y += 40
        
        self.output_checkboxes = []
        for i, port in enumerate(self.output_ports):
            display_name = port if len(port) < 60 else port[:57] + "..."
            checkbox = Checkbox(20, y, checkbox_size, display_name, self.small_font,
                              checked=(i in self.selected_outputs))
            self.output_checkboxes.append(checkbox)
            y += 35
        
        # Заголовок "MIDI Inputs"
        y += 50
        
        self.input_checkboxes = []
        for i, port in enumerate(self.input_ports):
            display_name = port if len(port) < 60 else port[:57] + "..."
            checkbox = Checkbox(20, y, checkbox_size, display_name, self.small_font,
                              checked=(i in self.selected_inputs))
            self.input_checkboxes.append(checkbox)
            y += 35
        
        # Заголовок "Lighting Output"
        y += 50
        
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
        
        if self.scrollbar:
            self.scrollbar.update_handle_size(content_height, self.content_rect.height)
            self.scrollbar.update_handle_position()
    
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
        
        offset = (self.menu_rect.x, self.menu_rect.y)
        
        # Кнопки
        if self.apply_button.handle_event(event, offset=offset):
            self.apply()
            return True
        
        if self.close_button.handle_event(event, offset=offset):
            self.close()
            return True
        
        if self.scrollbar.handle_event(event, offset=offset):
            self.scroll_offset = int(self.scrollbar.scroll_position * self.max_scroll)
            return True
        
        if event.type == pygame.MOUSEWHEEL:
            if self.menu_rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_offset = max(0, min(self.max_scroll, 
                                               self.scroll_offset - event.y * 30))
                if self.max_scroll > 0:
                    self.scrollbar.scroll_position = self.scroll_offset / self.max_scroll
                    self.scrollbar.update_handle_position()
                return True
        
        content_offset = (self.menu_rect.x + self.content_rect.x, 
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
                         len(self.lighting_checkboxes)) * 35 + 200
        content_surface = pygame.Surface((self.content_rect.width, content_height))
        content_surface.fill((30, 30, 40))
        
        # Рисуем секции на content_surface
        y = 20
        
        # MIDI Outputs
        section_title = self.small_font.render("MIDI Outputs (Playback):", True, (150, 200, 255))
        content_surface.blit(section_title, (20, y))
        y += 40
        
        if not self.output_ports:
            no_devices = self.small_font.render("No output devices found", True, (150, 150, 150))
            content_surface.blit(no_devices, (40, y))
            y += 30
        else:
            for checkbox in self.output_checkboxes:
                checkbox.draw(content_surface)
                y += 35
        
        # MIDI Inputs
        y += 30
        section_title = self.small_font.render("MIDI Inputs (Keyboard):", True, (150, 255, 150))
        content_surface.blit(section_title, (20, y))
        y += 40
        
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
        y += 40
        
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
        
        if self.max_scroll > 0:
            self.scrollbar.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        
        self.apply_button.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        self.close_button.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        
        hint = self.small_font.render("Scroll with mouse wheel or scrollbar | ESC to cancel", 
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
    def __init__(self, screen, font, small_font, channels_data: Dict[int, ChannelSettings]):
        self.screen = screen
        self.font = font
        self.small_font = small_font
        self.channels_data = channels_data
        self.active = False
        
        self.scroll_offset = 0
        self.max_scroll = 0
        
        self.checkboxes = {}
        self.color_pickers = {}
        self.close_button = None
        self.menu_rect = None
        self.content_rect = None
        self.scrollbar = None
        
        self.setup_ui()
    
    def setup_ui(self):
        """Настройка UI элементов"""
        width, height = self.screen.get_size()
        menu_width = min(850, width - 100)
        menu_height = min(600, height - 100)
        menu_x = (width - menu_width) // 2
        menu_y = (height - menu_height) // 2
        
        self.menu_rect = pygame.Rect(menu_x, menu_y, menu_width, menu_height)
        
        self.close_button = Button(
            menu_width - 110, menu_height - 50,
            100, 40, "Close", self.font
        )
        
        scrollbar_width = 20
        self.content_rect = pygame.Rect(
            10, 50,
            menu_width - 30 - scrollbar_width, menu_height - 100
        )
        
        self.scrollbar = ScrollBar(
            menu_width - 30,
            50,
            scrollbar_width,
            menu_height - 100
        )
        
        self.checkboxes = {}
        self.color_pickers = {}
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
            }
            
            color_picker = ColorPicker(520, y, 25)
            color_picker.current_color = settings.color
            self.color_pickers[channel] = color_picker
            
            y += 35
        
        content_height = len(self.channels_data) * 35 + 50
        self.max_scroll = max(0, content_height - self.content_rect.height)
        
        if self.scrollbar:
            self.scrollbar.update_handle_size(content_height, self.content_rect.height)
            self.scrollbar.update_handle_position()
    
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
            settings.color = self.color_pickers[channel].current_color
    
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
        
        if self.scrollbar.handle_event(event, offset=offset):
            self.scroll_offset = int(self.scrollbar.scroll_position * self.max_scroll)
            return True
        
        if event.type == pygame.MOUSEWHEEL:
            if self.menu_rect.collidepoint(pygame.mouse.get_pos()):
                palette_open = any(picker.active for picker in self.color_pickers.values())
                if not palette_open:
                    self.scroll_offset = max(0, min(self.max_scroll, 
                                                   self.scroll_offset - event.y * 20))
                    if self.max_scroll > 0:
                        self.scrollbar.scroll_position = self.scroll_offset / self.max_scroll
                        self.scrollbar.update_handle_position()
                return True
        
        content_offset = (self.menu_rect.x + self.content_rect.x, 
                         self.menu_rect.y + self.content_rect.y - self.scroll_offset)
        
        for channel, picker in self.color_pickers.items():
            if picker.handle_event(event, offset=content_offset):
                return True
        
        for channel, checkboxes in self.checkboxes.items():
            for checkbox_type, checkbox in checkboxes.items():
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
                checkbox.draw(content_surface)
        
        visible_area = pygame.Rect(0, self.scroll_offset, 
                                   self.content_rect.width, 
                                   self.content_rect.height)
        
        self.screen.blit(content_surface, 
                        (self.menu_rect.x + self.content_rect.x, 
                         self.menu_rect.y + self.content_rect.y),
                        visible_area)
        
        content_offset = (self.menu_rect.x + self.content_rect.x, 
                         self.menu_rect.y + self.content_rect.y - self.scroll_offset)
        
        for channel, picker in self.color_pickers.items():
            picker.draw(self.screen, offset=content_offset)
        
        if self.max_scroll > 0:
            self.scrollbar.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        
        self.close_button.draw(self.screen, offset=(self.menu_rect.x, self.menu_rect.y))
        
        hint = self.small_font.render("Click color box to change | Scroll with mouse wheel | ESC to close", 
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

class SettingsManager:
    """Менеджер для сохранения и загрузки настроек"""
    def __init__(self, settings_file="settings.json"):
        self.settings_file = settings_file
    
    def save_device_settings(self, output_ports, input_ports, lighting_ports, 
                            selected_outputs, selected_inputs, selected_lighting):
        """Сохранить настройки MIDI устройств с их именами"""
        # Сохраняем не индексы, а имена устройств и их индексы
        settings = {
            'selected_output_devices': [
                {'index': idx, 'name': output_ports[idx]} 
                for idx in selected_outputs if idx < len(output_ports)
            ],
            'selected_input_devices': [
                {'index': idx, 'name': input_ports[idx]} 
                for idx in selected_inputs if idx < len(input_ports)
            ],
            'selected_lighting_device': {
                'index': selected_lighting,
                'name': lighting_ports[selected_lighting] if 0 <= selected_lighting < len(lighting_ports) else None
            } if selected_lighting >= 0 else None
        }
        
        try:
            with open(self.settings_file, 'w', encoding='utf-8') as f:
                json.dump(settings, f, indent=2, ensure_ascii=False)
            print(f"Настройки сохранены в {self.settings_file}")
        except Exception as e:
            print(f"!Ошибка сохранения настроек: {e}")
    
    def load_device_settings(self):
        """Загрузить настройки MIDI устройств"""
        if not os.path.exists(self.settings_file):
            return None
        
        try:
            with open(self.settings_file, 'r', encoding='utf-8') as f:
                settings = json.load(f)
            print(f"Настройки загружены из {self.settings_file}")
            return settings
        except Exception as e:
            print(f"!Ошибка загрузки настроек: {e}")
            return None
    
    def validate_and_map_devices(self, settings, current_output_ports, 
                                  current_input_ports, current_lighting_ports):
        """
        Проверяет наличие сохранённых устройств и возвращает их новые индексы.
        Возвращает словарь с новыми индексами или None если что-то не найдено.
        """
        if not settings:
            return None
        
        result = {
            'outputs': [],
            'inputs': [],
            'lighting': -1
        }
        
        # Проверяем output устройства
        saved_outputs = settings.get('selected_output_devices', [])
        for device_info in saved_outputs:
            device_name = device_info.get('name')
            if not device_name:
                continue
            
            # Ищем устройство по имени в текущем списке
            found = False
            for idx, port_name in enumerate(current_output_ports):
                if port_name == device_name:
                    result['outputs'].append(idx)
                    found = True
                    print(f"Найдено MIDI output устройство: {device_name}")
                    break
            
            if not found:
                print(f"! MIDI output устройство не найдено: {device_name}")
                return None
        
        # Проверяем input устройства
        saved_inputs = settings.get('selected_input_devices', [])
        for device_info in saved_inputs:
            device_name = device_info.get('name')
            if not device_name:
                continue
            
            found = False
            for idx, port_name in enumerate(current_input_ports):
                if port_name == device_name:
                    result['inputs'].append(idx)
                    found = True
                    print(f"Найдено MIDI input устройство: {device_name}")
                    break
            
            if not found:
                print(f"! MIDI input устройство не найдено: {device_name}")
                return None
        
        # Проверяем lighting устройство
        saved_lighting = settings.get('selected_lighting_device')
        if saved_lighting:
            device_name = saved_lighting.get('name')
            if device_name:
                found = False
                for idx, port_name in enumerate(current_lighting_ports):
                    if port_name == device_name:
                        result['lighting'] = idx
                        found = True
                        print(f"Найдено MIDI lighting устройство: {device_name}")
                        break
                
                if not found:
                    print(f"! MIDI lighting устройство не найдено: {device_name}")
                    # Lighting необязательно, поэтому не возвращаем None
                    result['lighting'] = -1
        
        return result
    
    def save_channel_colors(self, channel_colors: Dict[int, tuple]):
        """Сохранить цвета каналов"""
        colors_data = {str(ch): list(color) for ch, color in channel_colors.items()}
        
        try:
            with open("channel_colors.json", 'w', encoding='utf-8') as f:
                json.dump(colors_data, f, indent=2)
            print(f"Цвета каналов сохранены")
        except Exception as e:
            print(f"!Ошибка сохранения цветов: {e}")
    
    def load_channel_colors(self) -> Optional[Dict[int, tuple]]:
        """Загрузить цвета каналов"""
        if not os.path.exists("channel_colors.json"):
            return None
        
        try:
            with open("channel_colors.json", 'r', encoding='utf-8') as f:
                colors_data = json.load(f)
            
            return {int(ch): tuple(color) for ch, color in colors_data.items()}
        except Exception as e:
            print(f"!Ошибка загрузки цветов: {e}")
            return None
            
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
        
        # НОВОЕ 1: Отступ перед началом воспроизведения
        self.playback_offset = 3.0  # 3 секунды
        
        self.play_line_offset = 10
        self.play_line_y = 0
        
        self.lookahead_time = 5.0
        self.lookbehind_time = 2.0
        
        self.note_gap = 0.02
        # Радиус скругления углов нот
        self.note_border_radius = 3
        
        self.midi_out_ports: List[rtmidi.MidiOut] = []
        self.midi_in_ports: List[rtmidi.MidiIn] = []
        self.midi_lighting_port: Optional[rtmidi.MidiOut] = None
        self.pressed_keys: Set[int] = set()
        
        self.note_index = 0
        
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
        self.device_menu = None
        self.file_menu = None
        
        self.settings_manager = SettingsManager()
        
        self.init_midi_with_settings()
        
        self.calculate_keyboard_layout()
    
    def init_midi_with_settings(self):
      """Инициализация MIDI с учётом сохранённых настроек"""
      saved_settings = self.settings_manager.load_device_settings()
      
      # Получаем текущие устройства
      temp_out = rtmidi.MidiOut()
      current_output_ports = temp_out.get_ports()
      temp_out.close_port() if hasattr(temp_out, 'close_port') else None
      
      temp_in = rtmidi.MidiIn()
      current_input_ports = temp_in.get_ports()
      temp_in.close_port() if hasattr(temp_in, 'close_port') else None
      
      current_lighting_ports = current_output_ports.copy()
      
      # Проверяем наличие сохранённых устройств по именам
      device_mapping = self.settings_manager.validate_and_map_devices(
        saved_settings, current_output_ports, current_input_ports, current_lighting_ports
      )
      
      if device_mapping:
        print("Все сохранённые MIDI устройства найдены")
        self.init_midi_from_selection(device_mapping)
      else:
        print("Требуется настройка MIDI устройств")
        self.show_device_menu()    

    def show_device_menu(self):
      """Показать меню выбора MIDI устройств"""
      # Пытаемся загрузить сохранённые настройки для предзаполнения
      saved_settings = self.settings_manager.load_device_settings()
      
      preselected_outputs = []
      preselected_inputs = []
      preselected_lighting = -1
      
      if saved_settings:
        # Получаем текущие устройства
        temp_out = rtmidi.MidiOut()
        current_output_ports = temp_out.get_ports()
        temp_out.close_port() if hasattr(temp_out, 'close_port') else None
        
        temp_in = rtmidi.MidiIn()
        current_input_ports = temp_in.get_ports()
        temp_in.close_port() if hasattr(temp_in, 'close_port') else None
        
        current_lighting_ports = current_output_ports.copy()
        
        # Пытаемся найти устройства по именам
        for device_info in saved_settings.get('selected_output_devices', []):
          device_name = device_info.get('name')
          for idx, port_name in enumerate(current_output_ports):
            if port_name == device_name:
              preselected_outputs.append(idx)
              break
        
        for device_info in saved_settings.get('selected_input_devices', []):
          device_name = device_info.get('name')
          for idx, port_name in enumerate(current_input_ports):
            if port_name == device_name:
              preselected_inputs.append(idx)
              break
        
        saved_lighting = saved_settings.get('selected_lighting_device')
        if saved_lighting:
          device_name = saved_lighting.get('name')
          if device_name:
            for idx, port_name in enumerate(current_lighting_ports):
              if port_name == device_name:
                preselected_lighting = idx
                break
      
      self.device_menu = MIDIDeviceMenu(
        self.screen, self.font, self.small_font,
        preselected_outputs=preselected_outputs,
        preselected_inputs=preselected_inputs,
        preselected_lighting=preselected_lighting
      )
      self.device_menu.open()
      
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
      
      if self.device_menu.result:
        self.init_midi_from_selection(self.device_menu.result)
        
        temp_out = rtmidi.MidiOut()
        output_ports = temp_out.get_ports()
        temp_out.close_port() if hasattr(temp_out, 'close_port') else None
        
        temp_in = rtmidi.MidiIn()
        input_ports = temp_in.get_ports()
        temp_in.close_port() if hasattr(temp_in, 'close_port') else None
        
        lighting_ports = output_ports.copy()
        
        self.settings_manager.save_device_settings(
          output_ports, input_ports, lighting_ports,
          set(self.device_menu.result['outputs']),
          set(self.device_menu.result['inputs']),
          self.device_menu.result['lighting']
        )
      else:
        print("MIDI устройства не выбраны")
            
    def init_midi_from_selection(self, selection: dict):
        try:
            for idx in selection['outputs']:
                midi_out = rtmidi.MidiOut()
                ports = midi_out.get_ports()
                if idx < len(ports):
                    midi_out.open_port(idx)
                    self.midi_out_ports.append(midi_out)
                    print(f"Открыт MIDI выход: {ports[idx]}")
            
            for idx in selection['inputs']:
                midi_in = rtmidi.MidiIn()
                ports = midi_in.get_ports()
                if idx < len(ports):
                    midi_in.open_port(idx)
                    midi_in.set_callback(self.midi_input_callback)
                    midi_in.ignore_types(False, False, False)
                    self.midi_in_ports.append(midi_in)
                    print(f"Открыт MIDI вход: {ports[idx]}")
            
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
        if self.file_menu:
            self.file_menu.setup_ui()
    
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
        if self.file_menu:
            self.file_menu.screen = self.screen
            self.file_menu.setup_ui()
    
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
            # ИСПРАВЛЕНИЕ: Останавливаем воспроизведение и сбрасываем состояние
            print(f"\nЗагрузка MIDI файла: {filename}")
            
            # Останавливаем текущее воспроизведение
            if self.playing:
                self.stop()
            
            # Очищаем старые данные
            self.notes = []
            self.active_notes.clear()
            self.waiting_notes.clear()
            self.current_time = 0.0
            self.note_index = 0
            self.channel_settings = {}
            
            # Загружаем новый файл
            self.midi_file = MidiFile(filename)
            
            tempo = 500000
            ticks_per_beat = self.midi_file.ticks_per_beat
            
            default_colors = [
                (100, 255, 100), (100, 200, 255), (255, 200, 100), (255, 100, 255),
                (255, 255, 100), (150, 255, 150), (150, 150, 255), (255, 150, 150),
                (200, 100, 255), (100, 255, 200), (255, 150, 100), (200, 255, 100),
                (100, 150, 255), (255, 100, 150), (150, 255, 255), (255, 200, 200),
            ]
            
            # НОВОЕ 2: Загружаем сохранённые цвета
            saved_colors = self.settings_manager.load_channel_colors()
            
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
                            # Используем сохранённый цвет или дефолтный
                            if saved_colors and msg.channel in saved_colors:
                                self.channel_settings[msg.channel].color = saved_colors[msg.channel]
                            else:
                                self.channel_settings[msg.channel].color = default_colors[msg.channel % len(default_colors)]
                        self.channel_settings[msg.channel].program = msg.program
                    
                    elif msg.type == 'note_on' and msg.velocity > 0:
                        key = (msg.note, msg.channel)
                        # НОВОЕ 1: Добавляем отступ к времени начала
                        active_notes_dict[key] = (current_time + self.playback_offset, msg.velocity)
                    
                    elif msg.type == 'note_off' or \
                         (msg.type == 'note_on' and msg.velocity == 0):
                        key = (msg.note, msg.channel)
                        if key in active_notes_dict:
                            start_time, velocity = active_notes_dict[key]
                            note = Note(
                                pitch=msg.note,
                                start_time=start_time,
                                # НОВОЕ 1: Добавляем отступ к времени окончания
                                end_time=current_time + self.playback_offset,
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
                    # Используем сохранённый цвет или дефолтный
                    if saved_colors and channel in saved_colors:
                        self.channel_settings[channel].color = saved_colors[channel]
                    else:
                        self.channel_settings[channel].color = default_colors[channel % len(default_colors)]
            
            print(f"Загружено {len(self.notes)} нот")
            print(f"Длительность: {self.total_time:.2f} секунд (с отступом {self.playback_offset}s)")
            print(f"Используемые каналы: {sorted(channels_used)}")
            
            # Отправляем program change для всех каналов
            self.setup_channel_programs()
            
            self.channel_menu = ChannelMenu(self.screen, self.font, self.small_font, 
                                           self.channel_settings)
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
        
        note_colors = {}
        for pitch, note_list in self.active_notes.items():
            for note in note_list:
                settings = self.channel_settings.get(note.channel)
                if settings:
                    note_colors[pitch] = settings.color
                    break
        
        for note in range(visible_min, visible_max + 1):
            note_in_octave = note % 12
            if note_in_octave not in [1, 3, 6, 8, 10]:
                x, width, height, _ = self.get_key_position(note)
                
                is_pressed_by_user = note in self.pressed_keys
                is_active = note in self.active_notes
                
                if is_active and note in note_colors:
                    color = note_colors[note]
                elif is_pressed_by_user:
                    color = self.colors['white_key_pressed']
                else:
                    color = self.colors['white_key']
                
                pygame.draw.rect(self.screen, color, (x, self.keyboard_y, width, height))
                pygame.draw.rect(self.screen, (0, 0, 0), (x, self.keyboard_y, width, height), 2)
        
        for note in range(visible_min, visible_max + 1):
            note_in_octave = note % 12
            if note_in_octave in [1, 3, 6, 8, 10]:
                x, width, height, _ = self.get_key_position(note)
                
                is_pressed_by_user = note in self.pressed_keys
                is_active = note in self.active_notes
                
                if is_active and note in note_colors:
                    color = note_colors[note]
                elif is_pressed_by_user:
                    color = self.colors['black_key_pressed']
                else:
                    color = self.colors['black_key']
                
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
            return settings.color if settings else (100, 255, 100)
    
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
        
        #Скругляем ноты с помощью border_radius
        note_rect = pygame.Rect(x + 2, note_y, width - 4, note_visual_height)
        pygame.draw.rect(self.screen, color, note_rect, border_radius=self.note_border_radius)
        
        border_color = (0, 0, 0) if not note.played else (60, 60, 60)
        pygame.draw.rect(self.screen, border_color, note_rect, 1, border_radius=self.note_border_radius)
    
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
            "D: Devices",
            "O: Open File",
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
        
        if self.file_menu:
            self.file_menu.draw()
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
                
                if self.file_menu and self.file_menu.handle_event(event):
                    if not self.file_menu.active and self.file_menu.selected_file:
                        self.load_midi(self.file_menu.selected_file)
                    continue

                if self.device_menu and self.device_menu.handle_event(event):
                    if not self.device_menu.active and self.device_menu.result:
                        for midi_out in self.midi_out_ports:
                            midi_out.close_port()
                        for midi_in in self.midi_in_ports:
                            midi_in.close_port()
                        if self.midi_lighting_port:
                            self.midi_lighting_port.close_port()
                        
                        self.midi_out_ports = []
                        self.midi_in_ports = []
                        self.midi_lighting_port = None
                        
                        self.init_midi_from_selection(self.device_menu.result)
                        
                        # Получаем текущие списки устройств
                        temp_out = rtmidi.MidiOut()
                        output_ports = temp_out.get_ports()
                        temp_out.close_port() if hasattr(temp_out, 'close_port') else None
                        
                        temp_in = rtmidi.MidiIn()
                        input_ports = temp_in.get_ports()
                        temp_in.close_port() if hasattr(temp_in, 'close_port') else None
                        
                        lighting_ports = output_ports.copy()
                        
                        # Сохраняем с именами устройств
                        self.settings_manager.save_device_settings(
                            output_ports, input_ports, lighting_ports,
                            set(self.device_menu.result['outputs']),
                            set(self.device_menu.result['inputs']),
                            self.device_menu.result['lighting']
                        )
                    continue
                
                if self.lighting_menu and self.lighting_menu.handle_event(event):
                    if not self.lighting_menu.active:
                        self.setup_lighting_programs()
                    continue
                
                if self.channel_menu and self.channel_menu.handle_event(event):
                    if not self.channel_menu.active:
                        # НОВОЕ 2: Сохраняем цвета каналов
                        channel_colors = {ch: settings.color for ch, settings in self.channel_settings.items()}
                        self.settings_manager.save_channel_colors(channel_colors)
                        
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
                    
                    elif event.key == pygame.K_d:
                        #if self.device_menu:
                            self.show_device_menu()
                            #self.device_menu.open()
                    
                    elif event.key == pygame.K_o:
                        if not self.file_menu:
                            self.file_menu = MIDIFileMenu(self.screen, self.font, self.small_font)
                        self.file_menu.open()
                    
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
                        elif self.file_menu and self.file_menu.active:
                            self.file_menu.close()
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
        print("\nНажмите 'O' для открытия MIDI файла")
    
    app.run()

if __name__ == "__main__":
    main()
