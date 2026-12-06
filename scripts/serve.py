#!/usr/bin/env python3
"""Bygg en läsbar HTML-utgåva av FSB och servera den på det lokala nätet.

Skriptet läser ``data/bibles/FSB.xml`` och skriver en read-only webbläsarvy
till ``data/build/html``. Bara den katalogen serveras, aldrig hela repot.
Sidan byggs om automatiskt när FSB.xml ändras.

Exempel:
    python3 scripts/serve.py
    python3 scripts/serve.py --port 8080
    python3 scripts/serve.py --build-only

Servern har ingen inloggning. Kör den bara på ett betrott nät och öppna
inte porten mot internet.
"""

from __future__ import annotations

import argparse
import html
import shutil
import socket
import sys
import threading
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
FSB_PATH = ROOT / "data" / "bibles" / "FSB.xml"
DEFAULT_OUTPUT = ROOT / "data" / "build" / "html"


@dataclass
class Book:
    number: int
    name: str
    chapters: list[tuple[int, list[tuple[int, str]]]]


def book_filename(number: int) -> str:
    return f"{number:02d}.html"


def read_books(source: Path) -> list[Book]:
    root = ET.parse(source).getroot()
    books: list[Book] = []
    for element in root.findall("BIBLEBOOK"):
        number = int(element.get("bnumber", "0"))
        name = element.get("bsname") or element.get("bname") or f"Bok {number}"
        chapters: list[tuple[int, list[tuple[int, str]]]] = []
        for chapter_element in element.findall("CHAPTER"):
            chapter_number = int(chapter_element.get("cnumber", "0"))
            verses = [
                (
                    int(verse_element.get("vnumber", "0")),
                    "".join(verse_element.itertext()).strip(),
                )
                for verse_element in chapter_element.findall("VERS")
            ]
            chapters.append((chapter_number, verses))
        books.append(Book(number=number, name=name, chapters=chapters))
    books.sort(key=lambda book: book.number)
    return books


def escape(value: str) -> str:
    return html.escape(value, quote=True)


def verse_body(text: str) -> str:
    if text:
        return escape(text)
    return '<span class="empty-verse">tom vers</span>'


SUN_ICON = """<svg class="icon-sun" xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>"""
MOON_ICON = """<svg class="icon-moon" xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>"""
GEAR_ICON = """<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>"""
CHEVRON_LEFT = """<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>"""
CHEVRON_RIGHT = """<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>"""


def theme_init_script() -> str:
    return """<script>
  (function () {
    try {
      if (localStorage.getItem('theme') === 'dark') {
        document.documentElement.classList.add('dark');
      }
      const size = localStorage.getItem('textSize');
      document.documentElement.dataset.textSize = (size === 'sm' || size === 'md' || size === 'lg') ? size : 'md';
    } catch (error) {
      document.documentElement.dataset.textSize = 'md';
    }
  })();
</script>"""


def render_book_modal(books: list[Book], current_book: Book) -> str:
    first_chapter = current_book.chapters[0][0] if current_book.chapters else 1

    def section(title: str, selection: list[Book]) -> str:
        items: list[str] = []
        for book in selection:
            is_current = book.number == current_book.number
            button_class = "modal-book-name active" if is_current else "modal-book-name"
            expanded = "true" if is_current else "false"
            hidden = "" if is_current else " hidden"
            chapters = "".join(
                f'<a class="chapter-btn{" current" if is_current and chapter == first_chapter else ""}" '
                f'data-chapter="{chapter}" href="{book_filename(book.number)}#kap{chapter}">{chapter}</a>'
                for chapter, _ in book.chapters
            )
            items.append(
                f'<div class="modal-book">\n'
                f'  <button type="button" class="{button_class}" aria-expanded="{expanded}">'
                f"{escape(book.name)}</button>\n"
                f'  <div class="chapter-grid" data-book="{book_filename(book.number)}"{hidden}>\n'
                f"    {chapters}\n"
                f"  </div>\n"
                f"</div>"
            )
        return (
            f'<div class="modal-section">\n'
            f'  <h2 class="modal-heading">{title}</h2>\n'
            f'  {"".join(items)}\n'
            f"</div>"
        )

    return f"""<div class="modal-overlay" id="book-modal" role="dialog" aria-modal="true" aria-label="Välj bok och kapitel" hidden>
  <div class="modal-content">
    {section("Gamla Testamentet", [book for book in books if book.number < 40])}
    {section("Nya Testamentet", [book for book in books if book.number >= 40])}
  </div>
</div>"""


def render_settings_modal() -> str:
    return """<div class="modal-overlay" id="settings-modal" role="dialog" aria-modal="true" aria-label="Inställningar" hidden>
  <div class="modal-content">
    <div class="modal-section">
      <h2 class="modal-heading">Textstorlek</h2>
      <div class="settings-row">
        <button type="button" class="settings-option size-sm" data-size-option="sm">Liten</button>
        <button type="button" class="settings-option size-md" data-size-option="md">Mellan</button>
        <button type="button" class="settings-option size-lg" data-size-option="lg">Stor</button>
      </div>
    </div>
    <div class="modal-section">
      <h2 class="modal-heading">Utseende</h2>
      <div class="settings-row">
        <button type="button" class="settings-option" data-theme-option="light">Ljust</button>
        <button type="button" class="settings-option" data-theme-option="dark">Mörkt</button>
      </div>
    </div>
    <div class="modal-section">
      <h2 class="modal-heading">Böcker</h2>
      <p class="settings-note">Öppna bokväljaren med knappen uppe till vänster.</p>
    </div>
  </div>
</div>"""


def app_script() -> str:
    return """<script>
(() => {
  const root = document.documentElement;
  const body = document.body;
  const bookName = body.dataset.bookName || '';
  const bookFile = body.dataset.bookFile || '';
  const bookButton = document.getElementById('book-button');
  const themeToggle = document.getElementById('theme-toggle');
  const settingsToggle = document.getElementById('settings-toggle');
  const bookModal = document.getElementById('book-modal');
  const settingsModal = document.getElementById('settings-modal');
  const prevButton = document.getElementById('prev-chapter');
  const nextButton = document.getElementById('next-chapter');
  const chapters = Array.from(document.querySelectorAll('.chapter'));
  let currentIndex = 0;

  function syncSettings() {
    const theme = root.classList.contains('dark') ? 'dark' : 'light';
    document.querySelectorAll('[data-theme-option]').forEach((button) => {
      button.classList.toggle('active', button.dataset.themeOption === theme);
    });
    document.querySelectorAll('[data-size-option]').forEach((button) => {
      button.classList.toggle('active', button.dataset.sizeOption === (root.dataset.textSize || 'md'));
    });
  }

  function setTheme(theme) {
    root.classList.toggle('dark', theme === 'dark');
    try {
      localStorage.setItem('theme', theme);
    } catch (error) {
      // Private browsing may block localStorage.
    }
    syncSettings();
  }

  function setTextSize(size) {
    root.dataset.textSize = size;
    try {
      localStorage.setItem('textSize', size);
    } catch (error) {
      // Private browsing may block localStorage.
    }
    syncSettings();
  }

  function openModal(modal) {
    if (!modal) return;
    if (modal !== bookModal) closeModal(bookModal);
    if (modal !== settingsModal) closeModal(settingsModal);
    modal.hidden = false;
    document.body.classList.add('modal-open');
  }

  function closeModal(modal) {
    if (!modal) return;
    modal.hidden = true;
    if ((!bookModal || bookModal.hidden) && (!settingsModal || settingsModal.hidden)) {
      document.body.classList.remove('modal-open');
    }
  }

  function closeAllModals() {
    closeModal(bookModal);
    closeModal(settingsModal);
  }

  document.querySelectorAll('.modal-overlay').forEach((overlay) => {
    overlay.addEventListener('click', (event) => {
      if (event.target === overlay) closeModal(overlay);
    });
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeAllModals();
  });

  themeToggle.addEventListener('click', () => {
    setTheme(root.classList.contains('dark') ? 'light' : 'dark');
  });

  settingsToggle.addEventListener('click', () => {
    syncSettings();
    openModal(settingsModal);
  });

  bookButton.addEventListener('click', () => {
    document.querySelectorAll('.modal-book-name').forEach((button) => {
      const isCurrent = button.nextElementSibling.dataset.book === bookFile;
      button.classList.toggle('active', isCurrent);
      button.setAttribute('aria-expanded', isCurrent ? 'true' : 'false');
      button.nextElementSibling.hidden = !isCurrent;
    });
    openModal(bookModal);
    const active = bookModal.querySelector('.modal-book-name.active');
    if (active) active.scrollIntoView({ block: 'nearest' });
  });

  document.querySelectorAll('[data-theme-option]').forEach((button) => {
    button.addEventListener('click', () => setTheme(button.dataset.themeOption));
  });

  document.querySelectorAll('[data-size-option]').forEach((button) => {
    button.addEventListener('click', () => setTextSize(button.dataset.sizeOption));
  });

  document.querySelectorAll('.modal-book-name').forEach((button) => {
    button.addEventListener('click', () => {
      const grid = button.nextElementSibling;
      const isOpen = !grid.hidden;
      document.querySelectorAll('.chapter-grid').forEach((other) => {
        other.hidden = true;
      });
      document.querySelectorAll('.modal-book-name').forEach((other) => {
        other.classList.remove('active');
        other.setAttribute('aria-expanded', 'false');
      });
      if (!isOpen) {
        grid.hidden = false;
        button.classList.add('active');
        button.setAttribute('aria-expanded', 'true');
      }
    });
  });

  document.querySelectorAll('.chapter-grid a').forEach((link) => {
    link.addEventListener('click', (event) => {
      if (!link.getAttribute('href').startsWith(bookFile + '#')) return;
      event.preventDefault();
      const targetId = link.getAttribute('href').split('#')[1];
      const target = document.getElementById(targetId);
      closeAllModals();
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        history.replaceState(null, '', '#' + targetId);
      }
    });
  });

  function applyChapter(index) {
    if (!chapters.length) return;
    currentIndex = index;
    const chapter = chapters[index];
    const number = chapter.dataset.chapter || String(index + 1);
    bookButton.textContent = bookName + ' ' + number;
    document.title = bookName + ' ' + number + ' - FSB';
    prevButton.disabled = index === 0;
    nextButton.disabled = index === chapters.length - 1;
    const grid = document.querySelector('.chapter-grid[data-book="' + bookFile + '"]');
    if (grid) {
      grid.querySelectorAll('.chapter-btn').forEach((link) => {
        link.classList.toggle('current', link.dataset.chapter === number);
      });
    }
  }

  function updateCurrentChapter() {
    if (!chapters.length) return;
    let index = 0;
    for (let i = 0; i < chapters.length; i += 1) {
      if (chapters[i].getBoundingClientRect().top <= 120) index = i;
    }
    applyChapter(index);
  }

  function goToChapter(offset) {
    const target = chapters[currentIndex + offset];
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      history.replaceState(null, '', '#' + target.id);
    }
  }

  prevButton.addEventListener('click', () => goToChapter(-1));
  nextButton.addEventListener('click', () => goToChapter(1));

  let ticking = false;
  window.addEventListener('scroll', () => {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(() => {
      updateCurrentChapter();
      ticking = false;
    });
  }, { passive: true });

  const match = window.location.hash.match(/^#kap([0-9]+)$/);
  let initialIndex = 0;
  if (match) {
    const target = document.getElementById('kap' + match[1]);
    const index = target ? chapters.indexOf(target) : -1;
    if (index >= 0) initialIndex = index;
  }

  syncSettings();
  applyChapter(initialIndex);
})();
</script>"""


def render_book(book: Book, books: list[Book]) -> str:
    sections: list[str] = []
    for chapter, verses in book.chapters:
        verse_markup = "".join(
            f'    <div class="verse" id="v{chapter}-{number}">'
            f'<span class="verse-num">{number}</span>'
            f'<span class="verse-text">{verse_body(text)}</span></div>\n'
            for number, text in verses
        )
        sections.append(
            f'  <section class="chapter" id="kap{chapter}" data-chapter="{chapter}">\n'
            f'    <h2 class="chapter-title">{escape(book.name)} {chapter}</h2>\n'
            f"{verse_markup}"
            f"  </section>\n"
        )

    first_chapter = book.chapters[0][0] if book.chapters else 1
    return f"""<!DOCTYPE html>
<html lang="sv" data-text-size="md">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="theme-color" content="#111217">
  <title>{escape(book.name)} {first_chapter} - FSB</title>
  <link rel="stylesheet" href="style.css">
  {theme_init_script()}
</head>
<body data-book-name="{escape(book.name)}" data-book-file="{book_filename(book.number)}">
  <div id="app">
    <header>
      <div class="header-top">
        <div class="nav-row">
          <button class="header-book-btn" id="book-button" type="button" aria-haspopup="dialog">{escape(book.name)} {first_chapter}</button>
        </div>
        <div class="controls-row">
          <button class="header-icon-btn" id="theme-toggle" type="button" aria-label="Byt mellan ljust och mörkt tema" title="Byt tema">
            {SUN_ICON}{MOON_ICON}
          </button>
          <button class="header-icon-btn" id="settings-toggle" type="button" aria-label="Inställningar" title="Inställningar">
            {GEAR_ICON}
          </button>
        </div>
      </div>
    </header>

    <main>
{''.join(sections)}      <div class="chapter-nav">
        <button class="nav-btn prev-btn" id="prev-chapter" type="button" aria-label="Föregående kapitel">{CHEVRON_LEFT}</button>
        <button class="nav-btn next-btn" id="next-chapter" type="button" aria-label="Nästa kapitel">{CHEVRON_RIGHT}</button>
      </div>
    </main>
  </div>

  {render_book_modal(books, book)}
  {render_settings_modal()}
  {app_script()}
</body>
</html>
"""


def render_index() -> str:
    return """<!DOCTYPE html>
<html lang="sv">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="refresh" content="0; url=40.html#kap1">
  <title>Fri Svensk Bibel</title>
  <script>window.location.replace('40.html#kap1');</script>
</head>
<body>
  <p><a href="40.html#kap1">Gå till Matteusevangeliet</a></p>
</body>
</html>
"""


CSS = """
:root {
  --bg: #faf9f7;
  --bg-alt: #f2f0ec;
  --text: #2d2d2d;
  --text-muted: #6b6b6b;
  --border: #e0ddd8;
  --accent: #3a7abf;
  --accent-hover: #2e66a5;
  --verse-hover: #f0eeeb;
  --verse-highlight: #fce8a0;
  --font: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --max-width: 720px;
  --header-bg: #fff;
  --text-size-xs: 0.85rem;
  --text-size-sm: 1rem;
  --text-size-md: 1.15rem;
  --text-size-lg: 1.30rem;
  --title-size-sm: 1.15rem;
  --title-size-md: 1.30rem;
  --title-size-lg: 1.45rem;
}

:root.dark {
  --bg: #1a1a1a;
  --bg-alt: #2a2a2a;
  --text: #e0ddd8;
  --text-muted: #999;
  --border: #333;
  --verse-hover: #2a2a2a;
  --verse-highlight: #4a4520;
  --header-bg: #222;
}

[hidden] {
  display: none !important;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html {
  font-size: 100%;
  scroll-behavior: smooth;
}

body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: var(--font);
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}

body.modal-open {
  overflow: hidden;
}

#app {
  max-width: var(--max-width);
  margin: 0 auto;
  padding: 0 16px 80px;
}

header {
  position: sticky;
  top: 0;
  z-index: 10;
  background: var(--bg);
  padding: 12px 0;
  margin: 0 -16px;
  padding-left: 16px;
  padding-right: 16px;
}

.header-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: nowrap;
}

.nav-row {
  display: flex;
  gap: 8px;
  flex: 0 0 auto;
  min-width: 0;
  align-items: center;
}

.header-book-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--bg-alt);
  color: var(--text);
  font-family: var(--font);
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
  padding: 0 20px;
  height: 48px;
  line-height: 1;
  appearance: none;
  -webkit-appearance: none;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  transition: background 0.15s, color 0.15s, border-color 0.15s, box-shadow 0.15s;
  max-width: min(65vw, 460px);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.header-book-btn:hover {
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.controls-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.header-icon-btn {
  border: 1px solid var(--border);
  border-radius: 50%;
  background: var(--bg-alt);
  color: var(--text);
  cursor: pointer;
  padding: 0;
  width: 48px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  appearance: none;
  -webkit-appearance: none;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  transition: background 0.15s, color 0.15s, border-color 0.15s, box-shadow 0.15s;
}

.header-icon-btn:hover {
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.header-icon-btn svg {
  display: block;
}

.header-icon-btn .icon-sun {
  display: none;
}

:root.dark .header-icon-btn .icon-sun {
  display: block;
}

:root.dark .header-icon-btn .icon-moon {
  display: none;
}

:root.dark .header-icon-btn {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
}

.chapter {
  scroll-margin-top: 80px;
}

.chapter-title {
  font-size: var(--title-size-md);
  letter-spacing: 0.08em;
  font-weight: 600;
  text-transform: uppercase;
  text-align: center;
  margin: 20px 0 16px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--border);
}

.verse {
  line-height: 1.6;
  scroll-margin-top: 80px;
}

.verse-num {
  vertical-align: super;
  margin-right: 0.1rem;
  color: var(--text-muted);
  font-size: var(--text-size-xs);
  font-feature-settings: "tnum";
  scroll-margin-top: 80px;
}

.verse-num:not(:first-child) {
  margin-left: 0.25rem;
}

.verse-text {
  hyphens: auto;
  -webkit-hyphens: auto;
}

.verse:target {
  border-radius: 2px;
  animation: verse-fade-out 3s ease-out forwards;
}

@keyframes verse-fade-out {
  from { background-color: var(--verse-highlight); }
  to { background-color: transparent; }
}

.chapter-nav {
  position: fixed;
  bottom: 12px;
  left: 50%;
  transform: translateX(-50%);
  width: min(100%, var(--max-width));
  display: flex;
  justify-content: space-between;
  padding: 0 16px;
  pointer-events: none;
  z-index: 5;
}

.nav-btn {
  pointer-events: auto;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: var(--header-bg);
  color: var(--text);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  appearance: none;
  -webkit-appearance: none;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  transition: background 0.15s, color 0.15s, border-color 0.15s, box-shadow 0.15s;
}

:root.dark .nav-btn {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
}

.nav-btn:hover:not(:disabled) {
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.nav-btn:disabled {
  opacity: 0.25;
  cursor: default;
}

.nav-btn svg {
  display: block;
}

.empty-verse {
  color: var(--text-muted);
  font-style: italic;
}

.modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 100;
  background: rgba(0, 0, 0, 0.3);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

:root.dark .modal-overlay {
  background: rgba(0, 0, 0, 0.5);
}

.modal-content {
  background: var(--header-bg);
  width: 100%;
  max-width: 520px;
  max-height: min(85vh, 600px);
  max-height: min(85dvh, 600px);
  overflow-y: auto;
  border-radius: 8px;
  box-shadow: 0 4px 32px rgba(0, 0, 0, 0.12);
  padding: 20px;
}

:root.dark .modal-content {
  box-shadow: 0 4px 32px rgba(0, 0, 0, 0.4);
}

.modal-section {
  margin-bottom: 20px;
}

.modal-heading {
  font-size: var(--text-size-xs);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--text-muted);
  margin: 0 0 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border);
}

.modal-book {
  margin-bottom: 1px;
}

.modal-book-name {
  display: block;
  width: 100%;
  text-align: left;
  border: none;
  background: none;
  color: var(--text);
  font-family: var(--font);
  font-size: var(--text-size-sm);
  padding: 7px 6px;
  cursor: pointer;
  border-radius: 3px;
  transition: background 0.12s;
  line-height: 1.3;
}

.modal-book-name:hover {
  background: var(--bg-alt);
}

.modal-book-name.active {
  font-weight: 700;
  color: var(--text);
}

.chapter-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 2px;
  padding: 4px;
  background: var(--bg-alt);
  border-radius: 10px;
}

.chapter-btn {
  border: none;
  border-radius: 8px;
  background: transparent;
  color: var(--text-muted);
  font-family: var(--font);
  font-size: var(--text-size-sm);
  padding: 6px 0;
  cursor: pointer;
  text-align: center;
  min-height: 32px;
  line-height: 1;
  text-decoration: none;
}

.chapter-btn:hover {
  background: var(--bg);
  color: var(--text);
}

.chapter-btn.current {
  background: var(--accent);
  color: #fff;
}

.settings-row {
  display: flex;
  gap: 0;
  background: var(--bg-alt);
  border-radius: 10px;
  padding: 3px;
}

.settings-option {
  flex: 1;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: var(--text-muted);
  font-family: var(--font);
  font-size: var(--text-size-sm);
  padding: 8px 12px;
  cursor: pointer;
  text-align: center;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}

.settings-option:hover {
  color: var(--text);
}

.settings-option.active {
  background: var(--accent);
  color: #fff;
}

.settings-option.size-sm {
  font-size: var(--text-size-sm);
}

.settings-option.size-md {
  font-size: var(--text-size-md);
}

.settings-option.size-lg {
  font-size: var(--text-size-lg);
}

.settings-note {
  color: var(--text-muted);
  font-size: var(--text-size-sm);
  margin: 0;
}

[data-text-size="sm"] .verse-text {
  font-size: var(--text-size-sm);
}

[data-text-size="sm"] .chapter-title {
  font-size: var(--title-size-sm);
}

[data-text-size="md"] .verse-text {
  font-size: var(--text-size-md);
}

[data-text-size="md"] .chapter-title {
  font-size: var(--title-size-md);
}

[data-text-size="lg"] .verse-text {
  font-size: var(--text-size-lg);
}

[data-text-size="lg"] .chapter-title {
  font-size: var(--title-size-lg);
}

::-webkit-scrollbar {
  width: 8px;
}

::-webkit-scrollbar-track {
  background: var(--bg-alt);
}

::-webkit-scrollbar-thumb {
  background: var(--border);
  border-radius: 4px;
}

@media (max-width: 480px) {
  #app {
    padding: 0 12px 80px;
  }
  header {
    padding: 8px 12px;
    margin: 0 -12px;
  }
  .header-book-btn {
    font-size: var(--text-size-sm);
    padding: 0 16px;
    max-width: calc(100vw - 136px);
  }
  .header-icon-btn svg {
    width: 22px;
    height: 22px;
  }
  .modal-overlay {
    align-items: flex-end;
    padding: 0;
  }
  .modal-content {
    max-width: 100%;
    max-height: 85vh;
    max-height: 85dvh;
    border-radius: 10px 10px 0 0;
    padding: 16px;
  }
  .modal-book-name {
    font-size: var(--text-size-md);
    padding: 10px 6px;
  }
  .chapter-btn {
    min-height: 38px;
    font-size: var(--text-size-md);
  }
  .settings-option {
    font-size: var(--text-size-md);
    padding: 10px 12px;
  }
  .header-book-btn:hover {
    background: var(--bg-alt);
    color: var(--text);
    border-color: var(--border);
  }
  .header-icon-btn:hover {
    background: var(--bg-alt);
    color: var(--text);
    border-color: var(--border);
  }
  .nav-btn:hover:not(:disabled) {
    background: var(--header-bg);
    color: var(--text);
    border-color: var(--border);
  }
}
"""


def build(source: Path = FSB_PATH, output: Path = DEFAULT_OUTPUT) -> int:
    books = read_books(source)
    if not books:
        raise RuntimeError(f"hittade inga böcker i {source}")

    temporary = output.with_name(output.name + ".tmp")
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)

    for book in books:
        (temporary / book_filename(book.number)).write_text(
            render_book(book, books), encoding="utf-8"
        )
    (temporary / "index.html").write_text(render_index(), encoding="utf-8")
    (temporary / "style.css").write_text(CSS, encoding="utf-8")

    if output.exists():
        shutil.rmtree(output)
    temporary.rename(output)
    return len(books)


def watched_mtime(paths: Iterable[Path]) -> tuple[float, ...]:
    values: list[float] = []
    for path in paths:
        try:
            values.append(path.stat().st_mtime)
        except OSError:
            values.append(0.0)
    return tuple(values)


def watch_and_rebuild(
    stop_event: threading.Event,
    source: Path,
    output: Path,
    interval: float = 2.0,
) -> None:
    watched = (source,)
    previous = watched_mtime(watched)
    while not stop_event.wait(interval):
        current = watched_mtime(watched)
        if current == previous:
            continue
        previous = current
        try:
            count = build(source, output)
            print(f"[serve] Byggde om {count} böcker.", flush=True)
        except Exception as error:  # noqa: BLE001 - keep serving the old build
            print(f"[serve] Kunde inte bygga om: {error}", file=sys.stderr, flush=True)


def primary_address() -> str | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 9))
        return str(sock.getsockname()[0])
    except OSError:
        return None
    finally:
        sock.close()


def printed_urls(bind: str, port: int) -> list[str]:
    if bind not in ("0.0.0.0", "::", ""):
        return [f"http://{bind}:{port}/"]
    urls: list[str] = []
    hostname = socket.gethostname()
    if hostname and "." not in hostname:
        urls.append(f"http://{hostname}.local:{port}/")
    address = primary_address()
    if address:
        urls.append(f"http://{address}:{port}/")
    return urls


class QuietHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - stdlib name
        status = str(args[1]) if len(args) > 1 else ""
        if status.startswith(("4", "5")):
            super().log_message(format, *args)


def serve(output: Path, bind: str, port: int) -> None:
    handler = partial(QuietHandler, directory=str(output))
    with ThreadingHTTPServer((bind, port), handler) as server:
        print(f"[serve] Serverar {output}", flush=True)
        for url in printed_urls(bind, port):
            print(f"[serve]   {url}", flush=True)
        print("[serve] Endast lokalt nät. Ingen inloggning. Ctrl+C för att stoppa.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n[serve] Stoppad.", flush=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bygg en läsbar HTML-utgåva av FSB och servera den lokalt."
    )
    parser.add_argument(
        "--bind",
        default="0.0.0.0",
        help="adress att lyssna på (standard: 0.0.0.0, alltså det lokala nätet)",
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="port att lyssna på (standard: 8000)"
    )
    parser.add_argument(
        "--build-only",
        action="store_true",
        help="bygg HTML-filerna men starta ingen server",
    )
    parser.add_argument(
        "--no-watch",
        action="store_true",
        help="bygg inte om automatiskt när FSB.xml ändras",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=FSB_PATH,
        help=f"XML-källa (standard: {FSB_PATH.relative_to(ROOT)})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"utkatalog (standard: {DEFAULT_OUTPUT.relative_to(ROOT)})",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not 1 <= args.port <= 65535:
        print("[serve] Porten måste vara mellan 1 och 65535.", file=sys.stderr)
        return 2
    if not args.source.exists():
        print(f"[serve] Hittar inte källfilen: {args.source}", file=sys.stderr)
        return 2

    try:
        count = build(args.source, args.output)
    except Exception as error:  # noqa: BLE001 - command line tool
        print(f"[serve] Bygget misslyckades: {error}", file=sys.stderr)
        return 1

    print(f"[serve] Byggde {count} böcker i {args.output}", flush=True)
    if args.build_only:
        return 0

    stop_event = threading.Event()
    watcher: threading.Thread | None = None
    if not args.no_watch:
        watcher = threading.Thread(
            target=watch_and_rebuild,
            args=(stop_event, args.source, args.output),
            daemon=True,
        )
        watcher.start()

    try:
        serve(args.output, args.bind, args.port)
    finally:
        stop_event.set()
        if watcher is not None:
            watcher.join(timeout=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
