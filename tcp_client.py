# py tcp_client.py <server_ip> [port]
"""Chore Chicken client. Sends commands, and prints whatever the coop sends back."""
import json
import os
import sys
import threading
from socket import *

serverName = '127.0.0.1'
serverPort = 12000

BANNER = r"""
      __//
     /.__.\      C H O R E   C H I C K E N
     \ \/ /      Bid it. Dodge it. Do it.
  '__/    \
   \-      )
    \_____/
_____|_|____
"""

HELP = """
Commands:
  add <reward 1-50> <chore name>   post a chore         add 15 Take out trash
  bid <id> want <points>           pay to GET it        bid 1 want 10
  bid <id> dodge <points>          pay to AVOID it      bid 1 dodge 25
  close <id>                       (poster) settle the bidding
  cancel <id>                      (poster) remove an open chore
  done <id>                        say you finished your chore
  confirm <id> / reject <id>       check someone else's work
  board                            show chores and your points
  scores                           show the pecking order
  help / quit

Rules: if anyone bids 'want', the highest wins the chore and pays that bid.
If everyone dodges, the LOWEST bid is stuck with it; everyone else pays theirs.
Use 'dodge 0' if you don't care. Ties are random.
"""


# One color per player, by join order. Same order as the window app:
# blue, orange, green, purple, pink, teal, gold, brown. Red is kept for errors.
PLAYER_COLORS = [75, 208, 114, 141, 212, 80, 220, 180]
ERROR_COLOR = 196
use_color = False
seats = {}    # player name -> join order
my_name = ''


def enable_color():
    """True if this terminal can show colors. Setting NO_COLOR turns them off."""
    if os.environ.get('NO_COLOR') or not sys.stdout.isatty():
        return False
    if os.name != 'nt':
        return os.environ.get('TERM') != 'dumb'
    try:  # Windows consoles need color codes switched on first
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.GetStdHandle(-11)  # standard output
        mode = ctypes.c_ulong()
        if not kernel.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel.SetConsoleMode(handle, mode.value | 0x0004))
    except (OSError, AttributeError):
        return False


def paint(text, color, bold=False):
    if not use_color or color is None:
        return text
    return f"\033[{'1;' if bold else ''}38;5;{color}m{text}\033[0m"


def seat_color(seat):
    return None if seat is None else PLAYER_COLORS[seat % len(PLAYER_COLORS)]


def player_color(name):
    return seat_color(seats.get(name))


def prompt():
    """Your own name, in your color, so you can tell the windows apart."""
    print(paint(my_name or 'coop', player_color(my_name), bold=True) + '> ', end='', flush=True)


def error(text):
    print(paint(f'! {text}', ERROR_COLOR, bold=True))


def parse_command(line):
    """Turn typed text into a message dict. Raises ValueError with a usage hint."""
    parts = line.split()
    command, args = parts[0].lower(), parts[1:]
    if command in ('board', 'scores') and not args:
        return {'type': command}
    if command in ('close', 'cancel', 'done', 'confirm', 'reject'):
        if len(args) != 1 or not args[0].isdecimal():
            raise ValueError(f'Usage: {command} <id>')
        return {'type': command, 'id': args[0]}
    if command == 'add':
        if len(args) < 2 or not args[0].isdecimal():
            raise ValueError('Usage: add <reward> <chore name>')
        return {'type': 'add', 'reward': int(args[0]), 'title': ' '.join(args[1:])}
    if command == 'bid':
        if len(args) != 3 or not args[0].isdecimal() or not args[2].isdecimal():
            raise ValueError('Usage: bid <id> want|dodge <points>')
        return {'type': 'bid', 'id': args[0], 'kind': args[1].lower(), 'amount': int(args[2])}
    raise ValueError("Unknown command. Type 'help'.")


def show(msg):
    kind = msg.get('type')
    global my_name
    if kind == 'event':
        if 'by' in msg:
            seats[msg['by']] = msg['seat']
        print('\n' + paint(f"* {msg['text']}", seat_color(msg.get('seat'))))
    elif kind == 'error':
        print()
        error(msg['text'])
    elif kind == 'welcome':
        my_name = msg['name']
        if 'seat' in msg:
            seats[my_name] = msg['seat']
        greeting = 'Welcome, new chick' if msg['new'] else 'Welcome back'
        print('\n' + paint(f"{greeting}, {my_name}!", player_color(my_name), bold=True)
              + "  Type 'help' for commands.")
    elif kind == 'board':
        print(f"\n=== THE COOP BOARD ===  your points: {msg['points']} ({msg['free']} free to bid)")
        if not msg['chores']:
            print('  No chores. Post one with: add <reward> <chore name>')
        for c in msg['chores']:
            if c['status'] == 'open':
                detail = f"open, {c['bids']} bid(s), yours: {c['my_bid'] or 'none'}, posted by {c['poster']}"
            elif c['status'] == 'assigned':
                detail = f"{c['assignee']} has to do it"
            else:
                detail = f"{c['assignee']} says done, needs confirm"
            print(f"  #{c['id']} {c['title']} (reward {c['reward']}) - {detail}")
    elif kind == 'scores':
        seats.update({name: i for i, name in enumerate(msg.get('players', []))})
        print('\n=== PECKING ORDER ===')
        for place, (name, points, here) in enumerate(msg['scores'], 1):
            tags = ('(online)' if here else '') + ('  <- YOU' if name == my_name else '')
            colored = paint(f'{name:<16}', player_color(name), bold=name == my_name)
            print(f"  {place}. {colored} {points:>4} pts {tags}")


def receive(reader, closing):
    """Background thread: print server messages as soon as they arrive."""
    try:
        for line in reader:
            show(json.loads(line))
            prompt()
    except (OSError, ValueError):
        pass
    if not closing.is_set():
        print()
        error('Lost connection to the coop. Press Enter to exit.')
        closing.set()


def main():
    global use_color
    use_color = enable_color()
    try:
        host = sys.argv[1] if len(sys.argv) > 1 else (
            input(f'Server IP address [{serverName}]: ').strip() or serverName)
        port = int(sys.argv[2]) if len(sys.argv) > 2 else serverPort
        print(BANNER)
        name = input('Your name: ').strip()
    except ValueError:
        sys.exit('Usage: py tcp_client.py <server_ip> [port]')
    except (EOFError, KeyboardInterrupt):
        sys.exit()

    try:
        clientSocket = create_connection((host, port), timeout=5)
    except (OSError, OverflowError) as e:
        sys.exit(f'Could not reach the coop at {host}:{port} ({e}).\n'
                 'Check that the server is running, the IP is right, both machines are on\n'
                 "the same network, and the server's firewall allows Python.")
    clientSocket.settimeout(None)
    reader = clientSocket.makefile('rb')

    def send(message):
        clientSocket.sendall((json.dumps(message) + '\n').encode())

    closing = threading.Event()
    try:
        # Log in before starting the background thread, so a bad name can exit cleanly.
        send({'type': 'login', 'name': name})
        reply = json.loads(reader.readline())
        if reply['type'] == 'error':
            sys.exit(paint(f"! {reply['text']}", ERROR_COLOR, bold=True))
        show(reply)

        threading.Thread(target=receive, args=(reader, closing), daemon=True).start()
        while not closing.is_set():
            line = input().strip()
            if closing.is_set() or line.lower() == 'quit':
                break
            if not line:
                prompt()
            elif line.lower() == 'help':
                print(HELP, end='')
                prompt()
            else:
                try:
                    send(parse_command(line))
                except ValueError as e:
                    error(e)
                    prompt()
    except (EOFError, KeyboardInterrupt):
        pass
    except (OSError, ValueError):
        error('Lost connection to the coop.')
    finally:
        closing.set()
        try:
            clientSocket.shutdown(SHUT_RDWR)
        except OSError:
            pass
        clientSocket.close()
    print('\nBye! Cluck cluck.')


if __name__ == '__main__':
    main()
