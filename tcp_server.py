# py tcp_server.py [port]
"""Chore Chicken server ("the coop"). Holds all points, chores and bids."""
import json
import os
import random
import sys
import threading
from socket import *

serverPort = 12000
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'coop_state.json')
START_POINTS = 100
MAX_REWARD = 50
MAX_LINE = 4096

lock = threading.Lock()   # guards state, online, and all sends
online = {}               # player name -> connection socket
state = {'players': {}, 'chores': {}, 'next_id': 1}


class GameError(Exception):
    """A request that breaks a rule. The message is sent back to that player."""


# ---------- terminal colors ----------
# The same player colors as the clients, by join order. Red is kept for problems.
PLAYER_COLORS = [75, 208, 114, 141, 212, 80, 220, 180]
ERROR_COLOR = 196
use_color = False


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
    if not use_color:
        return text
    return f"\033[{'1;' if bold else ''}38;5;{color}m{text}\033[0m"


# ---------- state ----------

def load_state():
    global state
    if not os.path.exists(STATE_FILE):
        return
    try:
        with open(STATE_FILE, encoding='utf-8') as f:
            state = json.load(f)
    except (OSError, ValueError) as e:
        sys.exit(f'Could not read {STATE_FILE}: {e}\nFix or delete it, then restart.')


def save_state():
    # Write to a temp file first so a crash cannot leave a half-written save.
    with open(STATE_FILE + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2)
    os.replace(STATE_FILE + '.tmp', STATE_FILE)


# ---------- networking ----------
# Every message is one JSON object on one line.

def send(conn, message):
    try:
        conn.sendall((json.dumps(message) + '\n').encode())
    except OSError:
        pass  # that client's own thread will notice and clean up


def seat(name):
    """Join order. Clients use it to give each player their own color."""
    return list(state['players']).index(name)


def broadcast(text, by):
    """Announce something to everyone. 'by' is the player who caused it."""
    print(paint(text, PLAYER_COLORS[seat(by) % len(PLAYER_COLORS)]))
    message = {'type': 'event', 'text': text, 'by': by, 'seat': seat(by)}
    for conn in online.values():
        send(conn, message)


# ---------- helpers ----------

def clean_text(value, limit, what):
    if not isinstance(value, str):
        raise GameError(f'{what} must be text.')
    value = ''.join(c for c in value if c.isprintable()).strip()
    if not value or len(value) > limit:
        raise GameError(f'{what} must be 1-{limit} characters.')
    return value


def whole_number(value, low, high, what):
    if type(value) is not int or not low <= value <= high:
        raise GameError(f'{what} must be a whole number from {low} to {high}.')
    return value


def get_chore(msg, status):
    chore_id = str(msg.get('id'))
    chore = state['chores'].get(chore_id)
    if chore is None:
        raise GameError(f'There is no chore #{chore_id}.')
    if chore['status'] != status:
        raise GameError(f"Chore #{chore_id} is '{chore['status']}', but that needs '{status}'.")
    return chore_id, chore


def free_points(name, ignore_id=None):
    """Points not already promised to bids on other open chores."""
    promised = sum(c['bids'][name]['amount']
                   for cid, c in state['chores'].items()
                   if c['status'] == 'open' and name in c['bids'] and cid != ignore_id)
    return state['players'][name] - promised


def board_message(name):
    chores = []
    for cid, c in state['chores'].items():
        if c['status'] == 'complete':
            continue
        mine = c['bids'].get(name)
        chores.append({'id': cid, 'title': c['title'], 'reward': c['reward'],
                       'status': c['status'], 'poster': c['poster'],
                       'assignee': c['assignee'], 'bids': len(c['bids']),
                       # bids are secret: you only ever see your own
                       'my_bid': f"{mine['kind']} {mine['amount']}" if mine else None})
    return {'type': 'board', 'chores': chores,
            'points': state['players'][name], 'free': free_points(name)}


# ---------- one handler per message type ----------

def do_add(name, msg):
    title = clean_text(msg.get('title'), 60, 'Chore name')
    reward = whole_number(msg.get('reward'), 1, MAX_REWARD, 'Reward')
    cid = str(state['next_id'])
    state['next_id'] += 1
    state['chores'][cid] = {'title': title, 'reward': reward, 'poster': name,
                            'status': 'open', 'assignee': None, 'bids': {}}
    broadcast(f"{name} posted chore #{cid}: {title} (reward {reward}). Place your bids!", name)


def do_bid(name, msg):
    cid, chore = get_chore(msg, 'open')
    kind = msg.get('kind')
    if kind not in ('want', 'dodge'):
        raise GameError("A bid is either 'want' or 'dodge'.")
    available = free_points(name, ignore_id=cid)
    amount = whole_number(msg.get('amount'), 0, 10**9, 'Bid')
    if amount > available:
        raise GameError(f'Not enough points: you have {available} free to bid.')
    chore['bids'][name] = {'kind': kind, 'amount': amount}
    broadcast(f"{name} slipped a secret bid under chore #{cid}.", name)


def do_close(name, msg):
    cid, chore = get_chore(msg, 'open')
    if name != chore['poster']:
        raise GameError(f"Only {chore['poster']} can close chore #{cid}.")
    bids = chore['bids']
    waiting = sorted(p for p in online if p not in bids)
    if waiting:
        raise GameError('Still waiting on bids from: ' + ', '.join(waiting))
    if len(bids) < 2:
        raise GameError('At least 2 players must bid before closing.')

    wants = {p: b['amount'] for p, b in bids.items() if b['kind'] == 'want'}
    if wants:
        # Highest 'want' takes the chore and pays. Dodgers pay nothing.
        top = max(wants.values())
        winner = random.choice([p for p, a in wants.items() if a == top])
        state['players'][winner] -= top
        result = f"{winner} wanted it most and paid {top}."
    else:
        # Everyone dodged: lowest bid gets stuck. Those who escape pay their bid.
        low = min(b['amount'] for b in bids.values())
        winner = random.choice([p for p, b in bids.items() if b['amount'] == low])
        paid = []
        for player, bid in bids.items():
            if player != winner:
                state['players'][player] -= bid['amount']
                paid.append(f"{player} paid {bid['amount']}")
        result = f"BAWK! {winner} is the Chore Chicken (dodged only {low}). " + ', '.join(paid) + '.'

    chore['status'] = 'assigned'
    chore['assignee'] = winner
    chore['bids'] = {}
    broadcast(f"Chore #{cid} '{chore['title']}' goes to {winner}. {result}", name)


def do_cancel(name, msg):
    cid, chore = get_chore(msg, 'open')
    if name != chore['poster']:
        raise GameError(f"Only {chore['poster']} can cancel chore #{cid}.")
    del state['chores'][cid]
    broadcast(f"{name} cancelled chore #{cid}. Bids are released.", name)


def do_done(name, msg):
    cid, chore = get_chore(msg, 'assigned')
    if name != chore['assignee']:
        raise GameError(f"Chore #{cid} belongs to {chore['assignee']}, not you.")
    chore['status'] = 'pending'
    broadcast(f"{name} says chore #{cid} is done. Someone else: confirm {cid} or reject {cid}.", name)


def do_confirm(name, msg):
    cid, chore = get_chore(msg, 'pending')
    worker = chore['assignee']
    if name == worker:
        raise GameError('No grading your own homework: someone else must confirm.')
    chore['status'] = 'complete'
    state['players'][worker] += chore['reward']
    broadcast(f"{name} confirmed chore #{cid}. {worker} earns {chore['reward']} points!", name)


def do_reject(name, msg):
    cid, chore = get_chore(msg, 'pending')
    if name == chore['assignee']:
        raise GameError('Someone else has to check your work.')
    chore['status'] = 'assigned'
    broadcast(f"{name} rejected chore #{cid}. {chore['assignee']}, back to scratching!", name)


def do_board(name, msg):
    send(online[name], board_message(name))


def do_scores(name, msg):
    ranked = sorted(state['players'].items(), key=lambda item: -item[1])
    send(online[name], {'type': 'scores', 'players': list(state['players']),
                        'scores': [[p, pts, p in online] for p, pts in ranked]})


HANDLERS = {'add': do_add, 'bid': do_bid, 'close': do_close, 'cancel': do_cancel,
            'done': do_done, 'confirm': do_confirm, 'reject': do_reject,
            'board': do_board, 'scores': do_scores}
READ_ONLY = ('board', 'scores')


# ---------- connections ----------

def login(conn, msg):
    if msg.get('type') != 'login':
        raise GameError('Log in first.')
    name = clean_text(msg.get('name'), 16, 'Name')
    if not name.isalnum():
        raise GameError('Name must be letters and numbers only.')
    # "sam" and "Sam" are the same chicken.
    name = next((p for p in state['players'] if p.lower() == name.lower()), name)
    if name in online:
        raise GameError(f'{name} is already in the coop from another window or machine.')
    is_new = name not in state['players']
    if is_new:
        state['players'][name] = START_POINTS
        save_state()
    online[name] = conn
    send(conn, {'type': 'welcome', 'name': name, 'new': is_new, 'seat': seat(name)})
    send(conn, board_message(name))
    broadcast(f'{name} strutted into the coop.', name)
    return name


def handle_client(conn, addr):
    name = None
    reader = conn.makefile('rb')
    try:
        while True:
            line = reader.readline(MAX_LINE + 1)
            if not line:
                break  # client closed the connection
            if len(line) > MAX_LINE:
                with lock:
                    send(conn, {'type': 'error', 'text': 'Message too long. Disconnecting.'})
                break
            with lock:
                try:
                    msg = json.loads(line.decode())
                    if not isinstance(msg, dict):
                        raise ValueError
                    if name is None:
                        name = login(conn, msg)
                        continue
                    kind = msg.get('type')
                    handler = HANDLERS.get(kind) if isinstance(kind, str) else None
                    if handler is None:
                        raise GameError('Unknown message type.')
                    handler(name, msg)
                    if kind not in READ_ONLY:
                        save_state()
                except GameError as e:
                    send(conn, {'type': 'error', 'text': str(e)})
                except (ValueError, RecursionError):
                    send(conn, {'type': 'error', 'text': 'Malformed message.'})
    except OSError as e:
        print(paint(f'Connection problem with {name or addr}: {e}', ERROR_COLOR, bold=True))
    finally:
        with lock:
            if name is not None and online.get(name) is conn:
                del online[name]
                broadcast(f'{name} flew the coop.', name)
        reader.close()
        conn.close()


def lan_address():
    """Best guess at this machine's network IP (no data is actually sent)."""
    probe = socket(AF_INET, SOCK_DGRAM)
    try:
        probe.connect(('10.255.255.255', 1))
        return probe.getsockname()[0]
    except OSError:
        return "(run ipconfig or ifconfig to find it)"
    finally:
        probe.close()


def main():
    global use_color
    use_color = enable_color()
    try:
        port = int(sys.argv[1]) if len(sys.argv) > 1 else serverPort
        serverSocket = socket(AF_INET, SOCK_STREAM)
        if os.name != 'nt':  # on Windows this would let two servers share a port
            serverSocket.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        serverSocket.bind(('', port))  # '' = accept from other machines too
        serverSocket.listen()
    except (ValueError, OverflowError):
        sys.exit('Usage: py tcp_server.py [port 1-65535]')
    except OSError as e:
        sys.exit(f'Cannot open port {port}: {e}. Is a server already running?')

    load_state()
    serverSocket.settimeout(1.0)  # lets Ctrl+C work on Windows
    print('The Chore Chicken coop is open!')
    address = lan_address()
    print(f'Window app:  py tcp_gui.py   then enter server IP {address}, port {port}')
    print(f'Terminal:    py tcp_client.py {address} {port}')
    try:
        while True:
            try:
                connectionSocket, addr = serverSocket.accept()
            except timeout:
                continue
            connectionSocket.setsockopt(SOL_SOCKET, SO_KEEPALIVE, 1)
            threading.Thread(target=handle_client, args=(connectionSocket, addr),
                             daemon=True).start()
    except KeyboardInterrupt:
        print('\nCoop closed. Progress is saved.')
    finally:
        serverSocket.close()


if __name__ == '__main__':
    main()
