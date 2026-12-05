# py tcp_gui.py
"""Chore Chicken window client (Tkinter). Talks to tcp_server.py over TCP."""
import json
import math
import queue
import threading
import tkinter as tk
from socket import *
from tkinter import font as tkfont

serverName = '127.0.0.1'
serverPort = 12000

# Barnyard palette
CREAM, WHITE, INK, MUTED = '#fdf3dc', '#fffdf8', '#3e2a23', '#8d776b'
BARN, BARN_DARK, YOLK, YOLK_HOVER = '#b23a2e', '#8c2a22', '#ffc533', '#ffb000'
STRAW, STRAW_LIGHT, WOOD = '#e9c46a', '#fbe7b2', '#a9744f'
SKY, GRASS, GREEN, SOFT = '#bfe3f2', '#8bbf5a', '#3f7d3a', '#f1e6cf'

# Each player gets one color, by join order: (chicken feathers, readable text).
# No reds here, because red means an error.
PLAYER_COLORS = [('#8fc1ee', '#1c62a8'), ('#f6a94a', '#a85300'), ('#a9d18e', '#35742f'),
                 ('#c3a6e0', '#6d3fa3'), ('#f4a6cd', '#b02a75'), ('#7fd1c4', '#00756a'),
                 ('#ffe27a', '#806600'), ('#c8946c', '#7a4520')]

FAMILY = 'TkDefaultFont'  # replaced once the window exists


def F(size, bold=False):
    """A font measured in pixels, so layouts line up on every screen."""
    return (FAMILY, -size, 'bold' if bold else 'normal')


class Connection:
    """The TCP side. A background thread reads; the window collects from a queue.

    Tkinter is not thread-safe, so the network threads never touch the window.
    """

    def __init__(self, host, port, name):
        self.inbox = queue.Queue()
        self.sock = None
        self.closed = False
        threading.Thread(target=self._run, args=(host, port, name), daemon=True).start()

    def _run(self, host, port, name):
        try:
            sock = create_connection((host, port), timeout=5)
            sock.settimeout(None)
            self.sock = sock
            if self.closed:
                sock.close()
                return
            self.send({'type': 'login', 'name': name})
            with sock.makefile('rb') as reader:
                for line in reader:
                    self.inbox.put(json.loads(line))
            reason = 'Lost connection to the coop.'
        except (OSError, OverflowError, ValueError) as e:
            reason = (f'Could not reach the coop ({e}).' if self.sock is None
                      else 'Lost connection to the coop.')
        self.inbox.put({'type': 'disconnected', 'text': reason})

    def send(self, message):
        try:
            self.sock.sendall((json.dumps(message) + '\n').encode())
        except (OSError, AttributeError):
            pass  # the reading thread reports the lost connection

    def close(self):
        self.closed = True
        if self.sock:
            try:
                self.sock.shutdown(SHUT_RDWR)
            except OSError:
                pass
            self.sock.close()


# ---------- drawing ----------

def round_rect(canvas, x1, y1, x2, y2, r, **options):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    points = []
    for cx, cy, start in [(x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0),
                          (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)]:
        for step in range(7):
            a = math.radians(start + step * 15)
            points += [cx + r * math.cos(a), cy + r * math.sin(a)]
    options.setdefault('outline', '')
    return canvas.create_polygon(points, **options)


def draw_chicken(c, x, y, size, body='#ffffff', tags=()):
    """A chicken in a size-by-size square whose top-left corner is (x, y)."""
    k = size / 72

    def p(*values):
        return [(x if i % 2 == 0 else y) + v * k for i, v in enumerate(values)]

    line = max(1, 1.8 * k)
    for leg in (28, 42):
        c.create_line(*p(leg, 55, leg, 68, leg + 8, 68), fill='#ef6c00',
                      width=max(1, 3 * k), capstyle='round', tags=tags)
    c.create_polygon(*p(18, 44, 1, 20, 14, 27, 13, 14, 28, 32), fill=body, outline=INK,
                     width=line, smooth=True, tags=tags)
    c.create_oval(*p(10, 27, 60, 61), fill=body, outline=INK, width=line, tags=tags)
    for cx, cy in ((41, 8), (48, 4), (55, 8)):
        c.create_oval(*p(cx, cy, cx + 9, cy + 12), fill=BARN, outline='', tags=tags)
    c.create_oval(*p(37, 11, 66, 40), fill=body, outline=INK, width=line, tags=tags)
    c.create_polygon(*p(64, 21, 73, 27, 63, 31), fill=YOLK, outline=INK, tags=tags)
    c.create_oval(*p(61, 31, 66, 41), fill=BARN, outline='', tags=tags)
    c.create_oval(*p(53, 19, 58, 25), fill=INK, outline='', tags=tags)
    c.create_arc(*p(20, 32, 46, 52), start=180, extent=180, style='arc',
                 outline=INK, width=line, tags=tags)


def draw_egg(c, x, y, w, h, fill=WHITE, outline=WOOD, tags=()):
    """An egg centred on (x, y): narrower at the top than the bottom."""
    points = []
    for step in range(32):
        a = 2 * math.pi * step / 32
        narrow = 1 + 0.13 * math.sin(a)
        points += [x + w / 2 * math.cos(a) * narrow, y + h / 2 * math.sin(a)]
    c.create_polygon(points, fill=fill, outline=outline, width=1.5, tags=tags)


def draw_nest(c, x, y, w, tags=()):
    h = w * 0.26
    c.create_oval(x - w / 2, y - h / 2, x + w / 2, y + h / 2, fill=STRAW, outline='', tags=tags)
    for i in range(9):  # loose straw
        left = x - w / 2 + i * w / 10
        c.create_line(left, y - h / 4 + (i % 3) * h / 5, left + w / 4, y + h / 3 - (i % 2) * h / 3,
                      fill=WOOD, tags=tags)


def draw_fence(c, width, bottom, height=24):
    for rail in (bottom - height * 0.62, bottom - height * 0.22):
        c.create_rectangle(0, rail, width, rail + 4, fill=SOFT, outline='')
    for x in range(4, int(width), 24):
        c.create_polygon(x, bottom, x, bottom - height + 6, x + 6, bottom - height,
                         x + 12, bottom - height + 6, x + 12, bottom, fill=WHITE, outline=STRAW)


def ellipsize(text, font, width):
    measure = tkfont.Font(font=font).measure
    if measure(text) <= width:
        return text
    while text and measure(text + '...') > width:
        text = text[:-1]
    return text + '...'


# ---------- rounded widgets ----------

class RoundButton(tk.Canvas):
    def __init__(self, parent, text, command, color=YOLK, hover=YOLK_HOVER,
                 ink=INK, width=None, height=36):
        width = width or tkfont.Font(font=F(14, True)).measure(text) + 32
        super().__init__(parent, width=width, height=height, bg=parent['bg'],
                         highlightthickness=0, takefocus=1, cursor='hand2')
        self.text, self.command, self.color, self.hover, self.ink = text, command, color, hover, ink
        self.enabled, self.over = True, False
        self.bind('<Enter>', lambda e: self.set_over(True))
        self.bind('<Leave>', lambda e: self.set_over(False))
        self.bind('<ButtonRelease-1>', self.released)
        self.bind('<Return>', lambda e: self.invoke())
        self.bind('<space>', lambda e: self.invoke())
        self.bind('<FocusIn>', lambda e: self.paint())
        self.bind('<FocusOut>', lambda e: self.paint())
        self.paint()

    def paint(self):
        self.delete('all')
        w, h = int(self['width']), int(self['height'])
        fill = SOFT if not self.enabled else self.hover if self.over else self.color
        focused = self.focus_displayof() is self
        round_rect(self, 1, 1, w - 1, h - 1, h / 2, fill=fill,
                   outline=INK if focused else '', width=2 if focused else 0)
        self.create_text(w / 2, h / 2, text=self.text, font=F(14, True),
                         fill=self.ink if self.enabled else MUTED)

    def set_over(self, over):
        self.over = over
        self.paint()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.configure(cursor='hand2' if enabled else 'arrow')
        self.paint()

    def released(self, event):
        # Only count the click if the pointer is still on the button.
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self):
        if self.enabled:
            self.command()


class RoundEntry(tk.Canvas):
    def __init__(self, parent, variable, width, height=36, justify='left'):
        super().__init__(parent, width=width, height=height, bg=parent['bg'], highlightthickness=0)
        self.entry = tk.Entry(self, textvariable=variable, font=F(15), bd=0, justify=justify,
                              highlightthickness=0, bg=WHITE, fg=INK, insertbackground=INK)
        self.window = self.create_window(width / 2, height / 2, window=self.entry,
                                         width=width - height * 0.7)
        self.entry.bind('<FocusIn>', lambda e: self.paint(BARN))
        self.entry.bind('<FocusOut>', lambda e: self.paint(STRAW))
        self.bind('<Configure>', lambda e: self.paint(STRAW))
        self.paint(STRAW)

    def paint(self, border):
        self.delete('shape')
        w = self.winfo_width() if self.winfo_width() > 1 else int(self['width'])
        h = int(self['height'])
        round_rect(self, 1, 1, w - 2, h - 2, h / 2, fill=WHITE, outline=border, width=2, tags='shape')
        self.coords(self.window, w / 2, h / 2)
        self.itemconfigure(self.window, width=w - h * 0.7)


class Stepper(tk.Frame):
    """A number box with - and + buttons."""

    def __init__(self, parent, variable, low, high):
        super().__init__(parent, bg=parent['bg'])
        self.variable, self.low, self.high = variable, low, high
        RoundButton(self, '-', lambda: self.step(-1), SOFT, STRAW_LIGHT, width=32, height=32).pack(side='left')
        RoundEntry(self, variable, 64, justify='center').pack(side='left', padx=3)
        RoundButton(self, '+', lambda: self.step(1), SOFT, STRAW_LIGHT, width=32, height=32).pack(side='left')

    def step(self, change):
        text = self.variable.get().strip()
        value = int(text) + change if text.isdecimal() else self.low
        self.variable.set(str(max(self.low, min(self.high, value))))


class Card(tk.Canvas):
    """A rounded white panel. Put widgets in .body."""

    def __init__(self, parent, pad=12, fit=True, height=100):
        super().__init__(parent, bg=parent['bg'], highlightthickness=0, height=height, width=100)
        self.pad, self.fit = pad, fit
        self.body = tk.Frame(self, bg=WHITE)
        self.window = self.create_window(pad, pad, window=self.body, anchor='nw')
        self.bind('<Configure>', lambda e: self.paint())
        if fit:  # grow to the height of the contents
            self.body.bind('<Configure>', lambda e: self.configure(height=e.height + 2 * pad))

    def paint(self):
        w, h = self.winfo_width(), self.winfo_height()
        self.delete('shape')
        round_rect(self, 2, 4, w - 1, h - 1, 18, fill=STRAW_LIGHT, tags='shape')  # soft shadow
        round_rect(self, 1, 1, w - 3, h - 4, 18, fill=WHITE, tags='shape')
        self.tag_lower('shape')
        self.itemconfigure(self.window, width=max(1, w - 2 * self.pad - 2))
        if not self.fit:
            self.itemconfigure(self.window, height=max(1, h - 2 * self.pad - 3))


class ScrollCanvas(tk.Canvas):
    """A canvas that is redrawn on resize and scrolls with the mouse wheel."""

    def __init__(self, parent, redraw, bg, **options):
        super().__init__(parent, bg=bg, highlightthickness=0, yscrollincrement=20, **options)
        self.bind('<Configure>', lambda e: redraw())
        self.bind('<MouseWheel>', lambda e: self.scroll(-1 if e.delta > 0 else 1))  # Windows, Mac
        self.bind('<Button-4>', lambda e: self.scroll(-1))  # Linux
        self.bind('<Button-5>', lambda e: self.scroll(1))

    def scroll(self, direction):
        if self.yview() != (0.0, 1.0):
            self.yview_scroll(direction * 2, 'units')

    def fit_content(self, height):
        self.configure(scrollregion=(0, 0, self.winfo_width(), max(height, self.winfo_height())))
        if height <= self.winfo_height():
            self.yview_moveto(0)


# ---------- how to play ----------

class HowToPlay(tk.Toplevel):
    """The rules as a picture guide instead of a paragraph."""
    WIDTH = 620

    def __init__(self, parent):
        super().__init__(parent, bg=CREAM)
        self.withdraw()  # stay hidden until drawn and positioned
        self.title('How to Play - Chore Chicken')
        self.resizable(False, False)
        self.transient(parent)
        w = self.WIDTH
        c = self.canvas = tk.Canvas(self, width=w, bg=CREAM, highlightthickness=0)
        c.pack()

        # barn roof banner
        c.create_rectangle(0, 0, w, 86, fill=BARN, outline='')
        for x in range(0, w, 46):
            c.create_line(x, 0, x, 86, fill=BARN_DARK)
        draw_fence(c, w, 86, 18)
        draw_chicken(c, 20, 6, 62)
        draw_chicken(c, w - 82, 6, 62, '#f6a94a')
        c.create_text(w / 2, 30, text='How to Play', font=F(28, True), fill=WHITE)
        c.create_text(w / 2, 55, text='Every chick starts with 100 eggs (points)',
                      font=F(13, True), fill=STRAW_LIGHT)

        y = 98
        y = self.step(y, 1, 'Lay a chore', 'Post any chore with a reward of 1-50 eggs.', 'nest')
        y = self.step(y, 2, 'Place a secret bid', 'Pick a chore card and choose a side:', 'bids')
        y = self.step(y, 3, 'Who gets it?',
                      'Anyone wants it: highest bid takes the chore and pays.\n'
                      'Everyone dodges: lowest bid is the Chore Chicken, who\n'
                      'pays nothing. All others pay their bid. Ties are random.', 'chicken')
        y = self.step(y, 4, 'Do it and get checked',
                      'Press Done. Someone else presses Confirm to pay\n'
                      'your reward, or Reject to send you back.', 'egg')
        c.create_text(w / 2, y + 8, font=F(12), fill=MUTED, justify='center',
                      text='The poster closes bidding once everyone online has bid (at least 2 bids).\n'
                           'You cannot promise more eggs than you have.')
        button = RoundButton(c, "Got it, let's cluck!", self.destroy, BARN, BARN_DARK, WHITE, width=220)
        c.create_window(w / 2, y + 50, window=button)
        c.configure(height=y + 78)

        self.bind('<Escape>', lambda e: self.destroy())
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        top = parent.winfo_rooty() + (parent.winfo_height() - (y + 78)) // 2
        self.geometry(f'+{max(0, x)}+{max(0, top)}')
        self.deiconify()
        button.focus_set()
        try:
            self.wait_visibility()
            self.grab_set()  # keep clicks in this popup until it closes
        except tk.TclError:
            pass

    def step(self, y, number, title, text, picture):
        """Draw one rounded rule card and return where the next one starts."""
        c, w = self.canvas, self.WIDTH
        tag = f'step{number}'
        c.create_text(116, y + 12, text=title, anchor='nw', font=F(16, True), fill=INK, tags=tag)
        body = c.create_text(116, y + 36, text=text, anchor='nw', font=F(13), fill=INK, tags=tag)
        bottom = c.bbox(body)[3]
        if picture == 'bids':
            for x, label, hint, color, ink in [(116, 'Want it', 'pay to GET it', GREEN, WHITE),
                                               (350, 'Dodge it', 'pay to AVOID it', YOLK, INK)]:
                round_rect(c, x, bottom + 7, x + 90, bottom + 33, 13, fill=color, tags=tag)
                c.create_text(x + 45, bottom + 20, text=label, font=F(13, True), fill=ink, tags=tag)
                c.create_text(x + 98, bottom + 20, text=hint, anchor='w', font=F(12), fill=MUTED, tags=tag)
            bottom += 33
        end = max(bottom + 12, y + 72)
        round_rect(c, 18, y + 3, w - 16, end + 3, 20, fill=STRAW_LIGHT, tags=(tag, 'back' + tag))
        round_rect(c, 16, y, w - 19, end, 20, fill=WHITE, tags=(tag, 'front' + tag))
        c.tag_lower('front' + tag)
        c.tag_lower('back' + tag)

        middle = (y + end) / 2
        if picture == 'nest':
            draw_nest(c, 66, middle + 14, 68, tags=tag)
            draw_egg(c, 55, middle + 1, 21, 28, tags=tag)
            draw_egg(c, 76, middle + 1, 21, 28, YOLK, tags=tag)
        elif picture == 'bids':
            draw_egg(c, 66, middle, 40, 52, '#fff6e0', tags=tag)
            c.create_text(66, middle + 2, text='?', font=F(24, True), fill=BARN, tags=tag)
        elif picture == 'chicken':
            draw_chicken(c, 36, middle - 31, 62, '#ffe27a', tags=tag)
        else:
            draw_nest(c, 66, middle + 17, 68, tags=tag)
            draw_egg(c, 66, middle - 1, 34, 44, YOLK, tags=tag)
        round_rect(c, 24, y + 8, 46, y + 30, 11, fill=BARN, tags=tag)
        c.create_text(35, y + 19, text=str(number), font=F(12, True), fill=WHITE, tags=tag)
        return end + 10


# ---------- the app ----------

class ChoreChickenApp:
    def __init__(self, root):
        global FAMILY
        families = set(tkfont.families(root))
        FAMILY = next((f for f in ('Segoe UI', 'Helvetica Neue', 'Inter', 'DejaVu Sans')
                       if f in families), tkfont.nametofont('TkDefaultFont').actual('family'))
        self.root = root
        self.conn = None
        self.name = None
        self.chores = {}       # id -> chore dict from the latest board message
        self.ranking = []      # [name, points, online] from the latest scores message
        self.picked = None     # id of the selected chore card
        self.points = self.free = 0
        self.seats = {}        # player name -> join order, used for colors
        self.rules_window = None
        root.title('Chore Chicken')
        root.configure(bg=CREAM)
        width = min(1080, root.winfo_screenwidth() - 40)
        height = min(720, root.winfo_screenheight() - 90)
        root.geometry(f'{width}x{height}')
        root.minsize(min(980, width), min(620, height))
        root.protocol('WM_DELETE_WINDOW', self.quit)
        self.build_login()
        self.build_game()
        self.show_login('')
        self.poll()

    # ---------- login screen ----------

    def build_login(self):
        # The whole screen is one canvas, so the card's round corners sit on the scenery.
        self.login_frame = self.yard = tk.Canvas(self.root, bg=SKY, highlightthickness=0)
        self.yard.bind('<Configure>', lambda e: self.paint_yard())
        f = self.login_card = tk.Frame(self.yard, bg=WHITE)
        f.bind('<Configure>', lambda e: self.paint_yard())
        self.card_window = self.yard.create_window(0, 0, window=f)  # created once, then moved
        title = tk.Canvas(f, width=310, height=150, bg=WHITE, highlightthickness=0)
        title.pack()
        draw_nest(title, 155, 82, 120)
        draw_chicken(title, 115, 4, 82)
        title.create_text(155, 112, text='Chore Chicken', font=F(30, True), fill=BARN)
        title.create_text(155, 138, text='Bid it. Dodge it. Do it.', font=F(13), fill=MUTED)

        self.host_var = tk.StringVar(self.root, value=serverName)
        self.port_var = tk.StringVar(self.root, value=str(serverPort))
        self.name_var = tk.StringVar(self.root)
        for label, var in [('Your name', self.name_var), ('Server IP', self.host_var),
                           ('Port', self.port_var)]:
            tk.Label(f, text=label, font=F(12, True), bg=WHITE, fg=MUTED).pack(anchor='w', padx=14, pady=(7, 1))
            box = RoundEntry(f, var, 310)
            box.pack()
            box.entry.bind('<Return>', lambda e: self.connect())

        self.connect_button = RoundButton(f, 'Enter the coop', self.connect, BARN, BARN_DARK,
                                          WHITE, width=310, height=42)
        self.connect_button.pack(pady=(14, 4))
        self.login_status = tk.Label(f, font=F(12), bg=WHITE, fg=BARN, wraplength=300, justify='center')
        self.login_status.pack()

    def paint_yard(self):
        c = self.yard
        w, h = c.winfo_width(), c.winfo_height()
        c.delete('art', 'shape')
        c.coords(self.card_window, w / 2, h / 2)
        c.create_oval(w - 130, 40, w - 60, 110, fill=YOLK, outline='')  # sun
        c.create_oval(-w * 0.3, h * 0.68, w * 0.75, h * 1.4, fill='#a5d173', outline='')
        c.create_rectangle(0, h * 0.8, w, h, fill=GRASS, outline='')
        # the coop house
        left, base = w * 0.04, h * 0.8
        c.create_rectangle(left + 15, base - 150, left + 215, base, fill=BARN, outline='')
        c.create_polygon(left, base - 145, left + 115, base - 245, left + 230, base - 145,
                         fill=BARN_DARK, outline=WHITE, width=5)
        c.create_oval(left + 92, base - 195, left + 138, base - 150, fill=INK, outline=WHITE, width=4)
        round_rect(c, left + 75, base - 95, left + 155, base + 10, 36, fill=INK, outline=WHITE, width=4)
        c.create_polygon(left + 80, base, left + 150, base, left + 185, base + 55,
                         left + 115, base + 55, fill=WOOD, outline='')  # ramp
        draw_fence(c, w, h * 0.8 + 6, 40)
        draw_chicken(c, w - 220, h * 0.8 - 25, 90, '#f6b04e')
        draw_chicken(c, w - 120, h * 0.8 + 20, 70)
        draw_chicken(c, left + 190, h * 0.8 + 30, 60, '#ffe27a')
        for x in (w - 250, w - 232, w - 215):
            draw_egg(c, x, h * 0.8 + 72, 15, 20)
        # the sign-in card, on top of the scenery
        cw, ch = self.login_card.winfo_reqwidth() + 44, self.login_card.winfo_reqheight() + 36
        x, y = (w - cw) / 2, (h - ch) / 2
        round_rect(c, x + 4, y + 6, x + cw + 4, y + ch + 6, 28, fill='#7fa9b8')
        round_rect(c, x, y, x + cw, y + ch, 28, fill=WHITE)
        c.addtag_all('art')
        c.dtag(self.card_window, 'art')

    # ---------- game screen ----------

    def build_game(self):
        self.game_frame = tk.Frame(self.root, bg=CREAM)
        g = self.game_frame

        self.header = tk.Canvas(g, height=132, bg=BARN, highlightthickness=0)
        self.header.pack(fill='x')
        self.header.bind('<Configure>', lambda e: self.paint_header())
        self.help_button = RoundButton(self.header, 'How to play', self.show_rules,
                                       BARN_DARK, '#74201a', WHITE, height=30)
        self.leave_button = RoundButton(self.header, 'Leave', self.leave, BARN_DARK, '#74201a',
                                        WHITE, height=30)

        body = tk.Frame(g, bg=CREAM)
        body.pack(fill='both', expand=True, padx=16, pady=(6, 14))
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, minsize=310)
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=CREAM)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 14))
        right = tk.Frame(body, bg=CREAM)
        right.grid(row=0, column=1, sticky='nsew')

        # left column: board, then the controls packed from the bottom up
        tk.Label(left, text='The Coop Board', font=F(19, True), bg=CREAM, fg=INK).pack(anchor='w')

        add = Card(left, pad=10)
        add.pack(side='bottom', fill='x')
        self.title_var = tk.StringVar(self.root)
        self.reward_var = tk.StringVar(self.root, value='10')
        row = add.body
        tk.Label(row, text='New chore', font=F(13, True), bg=WHITE, fg=INK).pack(side='left', padx=(4, 8))
        RoundButton(row, 'Post chore', self.add_chore, BARN, BARN_DARK, WHITE).pack(side='right')
        Stepper(row, self.reward_var, 1, 50).pack(side='right', padx=8)
        tk.Label(row, text='Reward', font=F(13), bg=WHITE, fg=MUTED).pack(side='right')
        box = RoundEntry(row, self.title_var, 120)
        box.pack(side='left', fill='x', expand=True, padx=(0, 10))
        box.entry.bind('<Return>', lambda e: self.add_chore())

        actions = Card(left, pad=10)
        actions.pack(side='bottom', fill='x', pady=(4, 8))
        bar = tk.Frame(actions.body, bg=WHITE, height=38)
        bar.pack(fill='x')
        bar.pack_propagate(False)
        self.hint = tk.Label(bar, font=F(13), bg=WHITE, fg=MUTED)
        self.bid_var = tk.StringVar(self.root, value='0')
        self.bid_box = tk.Frame(bar, bg=WHITE)
        tk.Label(self.bid_box, text='Your bid', font=F(13, True), bg=WHITE, fg=INK).pack(side='left', padx=(4, 8))
        Stepper(self.bid_box, self.bid_var, 0, 9999).pack(side='left', padx=(0, 10))
        styles = {'want': ('Want it', GREEN, '#31652d', WHITE),
                  'dodge': ('Dodge it', YOLK, YOLK_HOVER, INK),
                  'close': ('Close bidding', BARN, BARN_DARK, WHITE),
                  'cancel': ('Cancel chore', SOFT, STRAW, INK),
                  'done': ('Done', GREEN, '#31652d', WHITE),
                  'confirm': ('Confirm', GREEN, '#31652d', WHITE),
                  'reject': ('Reject', BARN, BARN_DARK, WHITE)}
        self.buttons = {key: RoundButton(bar, text, lambda k=key: self.act(k), color, hover, ink)
                        for key, (text, color, hover, ink) in styles.items()}

        self.board = ScrollCanvas(left, self.paint_board, CREAM, height=100, takefocus=1)
        self.board.pack(fill='both', expand=True, pady=(6, 0))
        self.board.bind('<Up>', lambda e: self.move_pick(-1))
        self.board.bind('<Down>', lambda e: self.move_pick(1))

        # right column
        pecking = Card(right, fit=False, height=250)
        pecking.pack(fill='both', expand=True, pady=(0, 10))
        tk.Label(pecking.body, text='Pecking Order', font=F(17, True), bg=WHITE, fg=INK).pack(anchor='w')
        self.scores = ScrollCanvas(pecking.body, self.paint_scores, WHITE, height=100, width=270)
        self.scores.pack(fill='both', expand=True)

        news = Card(right, fit=False, height=190)
        news.pack(fill='both')
        tk.Label(news.body, text='Coop News', font=F(17, True), bg=WHITE, fg=INK).pack(anchor='w')
        self.log = tk.Text(news.body, height=8, width=30, wrap='word', state='disabled', bd=0,
                           highlightthickness=0, bg=WHITE, fg=INK, font=F(12), spacing3=5)
        self.log.pack(fill='both', expand=True)
        self.log.tag_configure('error', foreground=BARN, background='#fbe3df', font=F(12, True))
        for number, (_, ink) in enumerate(PLAYER_COLORS):
            self.log.tag_configure(f'player{number}', foreground=ink, lmargin2=13)
        self.update_buttons()

    def paint_header(self):
        """Barn roof, title, and the big 'this is you' badge."""
        c = self.header
        w = c.winfo_width()
        c.delete('all')
        for x in range(0, w, 46):  # barn planks
            c.create_line(x, 0, x, 132, fill=BARN_DARK)
        draw_fence(c, w, 132, 26)
        draw_chicken(c, 18, 22, 78)
        c.create_text(108, 48, text='Chore Chicken', anchor='w', font=F(32, True), fill=WHITE)
        c.create_text(110, 78, text='Bid it. Dodge it. Do it.', anchor='w', font=F(13), fill=STRAW_LIGHT)
        c.create_window(w - 16, 12, window=self.leave_button, anchor='ne')
        c.create_window(w - 24 - int(self.leave_button['width']), 12, window=self.help_button, anchor='ne')
        if not self.name:
            return
        # identity badge, centred in the header
        name_width = tkfont.Font(font=F(30, True)).measure(self.name)
        bw = max(290, 112 + name_width + 24)
        x = max(345, min((w - bw) / 2 + 40, w - bw - 215))
        round_rect(c, x + 3, 15, x + bw + 3, 105, 45, fill=BARN_DARK)
        round_rect(c, x, 11, x + bw, 101, 45, fill=WHITE, outline=YOLK, width=5)
        c.create_oval(x + 12, 20, x + 84, 92, fill=SKY, outline='')
        draw_chicken(c, x + 18, 25, 60, self.colors(self.name)[0])
        c.create_text(x + 98, 31, text='YOU ARE', anchor='w', font=F(11, True), fill=MUTED)
        c.create_text(x + 96, 55, text=self.name, anchor='w', font=F(30, True),
                      fill=self.colors(self.name)[1])
        draw_egg(c, x + 104, 82, 12, 16, YOLK)
        c.create_text(x + 116, 82, text=f'{self.points} points  ({self.free} free)',
                      anchor='w', font=F(13, True), fill=INK)

    def paint_board(self):
        c = self.board
        w = c.winfo_width()
        c.delete('all')
        if not self.chores:
            mid = max(w / 2, 100)
            draw_nest(c, mid, 108, 150)
            for dx in (-24, 2, 28):
                draw_egg(c, mid + dx, 94, 26, 34)
            c.create_text(mid, 150, text='The nest is empty', font=F(17, True), fill=INK)
            c.create_text(mid, 174, text='Post a chore below to get things hatching.',
                          font=F(13), fill=MUTED)
            c.fit_content(200)
            return
        y = 2
        for cid, chore in self.chores.items():
            self.paint_chore(cid, chore, y, w)
            y += 82
        c.fit_content(y)

    def paint_chore(self, cid, chore, y, w):
        c = self.board
        tag = f'chore{cid}'
        picked = cid == self.picked
        status, mine = chore['status'], chore['assignee'] == self.name
        round_rect(c, 3, y + 3, w - 3, y + 76, 22, fill=STRAW_LIGHT, tags=tag)
        round_rect(c, 2, y, w - 5, y + 73, 22, fill='#fff3cc' if picked else WHITE,
                   outline=BARN if picked else '', width=3 if picked else 0, tags=tag)
        draw_nest(c, 42, y + 55, 52, tags=tag)
        draw_egg(c, 42, y + 32, 38, 48, YOLK if mine else '#fff6e0', tags=tag)
        c.create_text(42, y + 34, text=f"+{chore['reward']}", font=F(14, True), fill=INK, tags=tag)

        if status == 'open':
            poster = 'you' if chore['poster'] == self.name else chore['poster']
            detail = f"Posted by {poster}  |  {chore['bids']} secret bid(s)"
            label, color, ink = 'BIDDING', STRAW, INK
        elif status == 'assigned':
            detail = 'You have to do this one' if mine else f"{chore['assignee']} has to do it"
            label, color, ink = ('YOUR CHORE', BARN, WHITE) if mine else ('ASSIGNED', SOFT, INK)
        else:
            who = 'You say' if mine else f"{chore['assignee']} says"
            detail = f'{who} it is done. Waiting for a check.'
            label, color, ink = 'NEEDS CHECK', SKY, INK
        c.create_text(80, y + 25, text=ellipsize(chore['title'], F(17, True), w - 225), anchor='w',
                      font=F(17, True), fill=INK, tags=tag)
        c.create_text(80, y + 51, text=ellipsize(detail, F(12), w - 225), anchor='w',
                      font=F(12), fill=MUTED, tags=tag)
        round_rect(c, w - 128, y + 13, w - 20, y + 37, 12, fill=color, tags=tag)
        c.create_text(w - 74, y + 25, text=label, font=F(11, True), fill=ink, tags=tag)
        if status == 'open':
            bid = f"You: {chore['my_bid']}" if chore['my_bid'] else 'No bid from you'
            c.create_text(w - 74, y + 52, text=bid, font=F(12, bool(chore['my_bid'])),
                          fill=GREEN if chore['my_bid'] else MUTED, tags=tag)
        c.tag_bind(tag, '<Button-1>', lambda e, i=cid: self.select(i))

    def paint_scores(self):
        c = self.scores
        w = c.winfo_width()
        c.delete('all')
        y = 4
        for place, (name, points, online) in enumerate(self.ranking, 1):
            me = name == self.name
            if me:
                round_rect(c, 1, y, w - 2, y + 46, 23, fill=YOLK)
            c.create_text(15, y + 23, text=str(place), font=F(13, True), fill=INK if me else MUTED)
            c.create_oval(28, y + 4, 66, y + 42, fill=SKY, outline='')
            draw_chicken(c, 32, y + 8, 31, self.colors(name)[0])
            label = ellipsize(name, F(14, True), w - 165)
            c.create_text(76, y + 15, text=label, anchor='w', font=F(14, True),
                          fill=INK if me else self.colors(name)[1])
            c.create_oval(76, y + 29, 84, y + 37, fill=GREEN if online else MUTED, outline='')
            state = 'online' if online else 'away'
            c.create_text(89, y + 33, text=f'{state}  |  YOU' if me else state, anchor='w',
                          font=F(11, me), fill=INK if me else MUTED)
            c.create_text(w - 30, y + 23, text=str(points), anchor='e', font=F(17, True), fill=INK)
            draw_egg(c, w - 18, y + 23, 12, 16, WHITE)
            y += 51
        c.fit_content(y)

    def colors(self, name):
        """(feathers, text color) for a player."""
        return PLAYER_COLORS[self.seats.get(name, 0) % len(PLAYER_COLORS)]

    def show_rules(self):
        if self.rules_window and self.rules_window.winfo_exists():
            self.rules_window.lift()
        else:
            self.rules_window = HowToPlay(self.root)

    def show_login(self, status):
        if self.rules_window and self.rules_window.winfo_exists():
            self.rules_window.destroy()
        self.game_frame.pack_forget()
        self.login_frame.pack(fill='both', expand=True)
        self.login_status.config(text=status)
        self.connect_button.set_enabled(True)

    def show_game(self):
        self.login_frame.pack_forget()
        self.game_frame.pack(fill='both', expand=True)
        self.paint_header()
        self.board.focus_set()

    # ---------- actions ----------

    def connect(self):
        if self.conn:
            return  # already trying
        host, name = self.host_var.get().strip(), self.name_var.get().strip()
        port = self.port_var.get().strip()
        if not host or not name or not port.isdecimal() or not 0 < int(port) < 65536:
            self.login_status.config(text='Enter your name, a server IP and a port (1-65535).')
            return
        self.login_status.config(text='Connecting...')
        self.connect_button.set_enabled(False)
        self.conn = Connection(host, int(port), name)

    def leave(self, status=''):
        if self.conn:
            self.conn.close()
        self.conn = self.name = self.picked = None
        self.chores, self.ranking, self.seats = {}, [], {}
        self.root.title('Chore Chicken')
        self.log.config(state='normal')
        self.log.delete('1.0', 'end')
        self.log.config(state='disabled')
        self.paint_board()
        self.paint_scores()
        self.update_buttons()
        self.show_login(status)

    def number(self, var, what):
        text = var.get().strip()
        if not text.isdecimal():
            self.write(f'{what} must be a whole number.', 'error')
            return None
        return int(text)

    def select(self, cid):
        self.picked = cid
        self.board.focus_set()
        self.paint_board()
        self.update_buttons()

    def move_pick(self, step):
        ids = list(self.chores)
        if not ids:
            return
        index = ids.index(self.picked) + step if self.picked in ids else 0
        index = max(0, min(len(ids) - 1, index))
        self.select(ids[index])
        total = len(ids) * 82 + 2
        top, bottom = self.board.yview()
        if index * 82 / total < top or (index + 1) * 82 / total > bottom:
            self.board.yview_moveto(index * 82 / total)

    def act(self, key):
        chore = self.chores.get(self.picked)
        if not chore or not self.conn:
            return
        if key in ('want', 'dodge'):
            amount = self.number(self.bid_var, 'Bid')
            if amount is not None:
                self.conn.send({'type': 'bid', 'id': chore['id'], 'kind': key, 'amount': amount})
        else:
            self.conn.send({'type': key, 'id': chore['id']})

    def add_chore(self):
        reward = self.number(self.reward_var, 'Reward')
        title = self.title_var.get().strip()
        if not title:
            self.write('Type a chore name first.', 'error')
        elif reward is not None and self.conn:
            self.conn.send({'type': 'add', 'title': title, 'reward': reward})
            if 1 <= reward <= 50 and len(title) <= 60:
                self.title_var.set('')  # keep the text if the server will refuse it

    def update_buttons(self):
        """Show only what makes sense for the selected chore. The server still checks."""
        show = []
        c = self.chores.get(self.picked)
        hint = 'Click a chore card to see what you can do.'
        if c:
            if c['status'] == 'open':
                show = ['want', 'dodge']
                if c['poster'] == self.name:
                    show += ['close', 'cancel']
            elif c['status'] == 'assigned':
                if c['assignee'] == self.name:
                    show = ['done']
                    hint = 'Finished? Tell the flock.'
                else:
                    hint = f"Waiting for {c['assignee']} to finish."
            elif c['assignee'] != self.name:
                show = ['confirm', 'reject']
                hint = f"Did {c['assignee']} really do it?"
            else:
                hint = 'Waiting for someone else to check your work.'
        for widget in [self.hint, self.bid_box, *self.buttons.values()]:
            widget.pack_forget()
        if 'want' in show:
            self.bid_box.pack(side='left')
        else:
            self.hint.config(text=hint)
            self.hint.pack(side='left', padx=4)
        for key, button in self.buttons.items():
            button.set_enabled(key in show)
            if key in show:
                # bidding buttons sit by the bid box; the rest go on the right
                side = 'right' if key in ('close', 'cancel') else 'left'
                button.pack(side=side, padx=3)

    # ---------- messages from the server ----------

    def poll(self):
        """Runs on the window's thread every 100 ms."""
        while self.conn:
            try:
                msg = self.conn.inbox.get_nowait()
            except queue.Empty:
                break
            self.handle(msg)
        self.root.after(100, self.poll)

    def handle(self, msg):
        kind = msg.get('type')
        if kind == 'welcome':
            self.name = msg['name']
            self.seats[self.name] = msg.get('seat', 0)
            self.root.title(f'Chore Chicken - {self.name}')
            self.show_game()
            greeting = 'Welcome, new chick' if msg['new'] else 'Welcome back'
            self.write(f'{greeting}, {self.name}!', self.news_tag(msg.get('seat')))
        elif kind == 'event':
            if 'by' in msg:
                self.seats[msg['by']] = msg['seat']
            self.write(msg['text'], self.news_tag(msg.get('seat')))
            # Something changed, so ask for fresh data.
            self.conn.send({'type': 'board'})
            self.conn.send({'type': 'scores'})
        elif kind == 'board':
            self.chores = {c['id']: c for c in msg['chores']}
            if self.picked not in self.chores:
                self.picked = None
            self.points, self.free = msg['points'], msg['free']
            self.paint_header()
            self.paint_board()
            self.update_buttons()
        elif kind == 'scores':
            self.ranking = msg['scores']
            self.seats.update({name: i for i, name in enumerate(msg.get('players', []))})
            self.paint_header()
            self.paint_scores()
        elif kind == 'error':
            if self.name is None:  # login was refused, for example a duplicate name
                self.leave(msg['text'])
            else:
                self.write(msg['text'], 'error')
        elif kind == 'disconnected':
            self.leave(msg['text'])

    def news_tag(self, seat):
        return '' if seat is None else f'player{seat % len(PLAYER_COLORS)}'

    def write(self, text, tag=''):
        mark = '! ' if tag == 'error' else '\u25cf '  # a dot in the player's color
        self.log.config(state='normal')
        self.log.insert('end', mark + text + '\n', tag)
        self.log.see('end-2c')
        self.log.config(state='disabled')

    def quit(self):
        if self.conn:
            self.conn.close()
        self.root.destroy()


if __name__ == '__main__':
    window = tk.Tk()
    ChoreChickenApp(window)
    window.mainloop()
