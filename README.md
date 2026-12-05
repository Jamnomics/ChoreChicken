# Chore Chicken

A client-server chore auction for roommates and families, using Python TCP sockets.
Standard library only (Python 3.7 or newer).

## Window app (Tkinter)

1. **Machine A:** `py tcp_server.py`
2. **Machine B:** copy `tcp_gui.py` over, run `py tcp_gui.py`, then enter A's IP, the port and your name.
3. For a second player on A, run `py tcp_gui.py` in another terminal and keep `127.0.0.1`.

Each player has their own color on their name, chicken and Coop News lines.
The server's log colors each announcement the same way.
The terminal client uses the same colors for news, your prompt and the scores (set `NO_COLOR=1` to turn them off).
Select a chore in the table to see which buttons apply. Window and terminal players can share one game.
Tkinter comes with the python.org installer for Windows. On Linux you may need the `python3-tk` package.

## Run it on two machines (terminal version)

Both machines should be on the same Wi-Fi or LAN.

1. **Machine A (server):** `py tcp_server.py`
   It prints the command other machines should use, including its IP address.
2. **Machine B (client):** copy `tcp_client.py` over, then run `py tcp_client.py 192.168.1.23`
   (use the IP that Machine A printed).
3. For a second player on Machine A, open another terminal: `py tcp_client.py 127.0.0.1`

On Mac or Linux, type `python3` instead of `py`.

**If B cannot connect:**
- Allow Python through A's firewall (on Windows, allow it on *Private* networks when asked).
- Check A's IP with `ipconfig` (Windows) or `ifconfig` / `ip addr` (Mac/Linux). A VPN can make the printed one wrong.
- Guest and campus Wi-Fi often block device-to-device traffic. A phone hotspot is a quick alternative.

## Rules

- Everyone starts with 100 points.
- Anyone can post a chore with a reward of 1-50 points.
- Each player places one secret bid per chore: `want` or `dodge`. Bidding again replaces it.
- The poster closes the bidding, once all online players (and at least 2 players) have bid.
  - If anyone bid `want`: the highest takes the chore and pays that bid.
  - If everyone bid `dodge`: the lowest is the **Chore Chicken** and does it, paying nothing.
    Everyone else pays their bid to escape.
  - Ties are random.
- The worker types `done`; a different player types `confirm` (reward paid) or `reject`.
- You cannot promise more points than you have across all open bids.

## Sample round

| Sam (poster)       | Alex              |
|--------------------|-------------------|
| `add 20 Dishes`    |                   |
| `bid 1 dodge 15`   | `bid 1 dodge 5`   |
| `close 1`          |                   |
|                    | `done 1`          |
| `confirm 1`        |                   |
| `scores`           |                   |

Sam pays 15 to escape. Alex does the dishes and earns 20. Sam has 85, Alex has 120.

## How it works

The server owns all state; clients only send requests and display replies.
The server also pushes announcements to everyone without being asked.
Each message is one line of JSON, so messages cannot run together or split in TCP.

| Direction        | Message types |
|------------------|---------------|
| Client to server | `login`, `add`, `bid`, `close`, `cancel`, `done`, `confirm`, `reject`, `board`, `scores` |
| Server to client | `welcome`, `event`, `error`, `board`, `scores` |

A chore moves from `open` to `assigned` to `pending` to `complete`.

**Saved state:** points, chores and bids are written to `coop_state.json` next to the server,
so they survive restarts. Delete that file to reset the game.

**Handled errors:** server unreachable or lost, port already in use, name already online,
bad or oversized message, unknown chore, wrong chore status, overbidding, not your chore,
confirming your own work, closing too early, damaged save file.

## Limits

- No passwords or encryption: use it only on a network you trust. Anyone on it can log in as any offline name.
- The poster picks the reward, so the household has to keep it honest.
- If a machine loses Wi-Fi without disconnecting, its name may stay "online" for a long time.
  Restarting the server clears it.
