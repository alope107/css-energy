# A session with the Mac's Safari

What to do when you sit at the Mac: about 15 minutes, of which 2 are yours. The checks run from the devcontainer; Safari only
has to be there. (How the driver works, and what it can't do: [README.md](README.md#safari-on-the-mac-host).)

## On the Mac

The first time ever:

1. Safari > Settings > Advanced > tick **Show features for web developers**.
2. In the menu bar: Develop > **Allow Remote Automation** (in some versions Settings > Developer).
3. In Terminal: `safaridriver --enable` (asks for your password).

Every time, in Terminal, and leave it running:

```sh
caffeinate -d safaridriver -p 4444
```

(`caffeinate -d` keeps the display awake: Safari draws no frames on a dark one, and every check waits for frames.)

## In the devcontainer

```sh
node shared/js/safarirun.js
```

It says what it waits for, if anything is missing. Then a Safari window with an orange address bar opens and closes several
times. **Leave it alone and visible:** a click in it ends the session, and behind another window it draws no frames.

At the end it prints a folder, `safari-runs/<time>/`. Open its `index.html`: every PASS and FAIL line, and each page's picture from
Safari beside the ones from the same WebKit here and from Chromium. `results.txt` has the same lines to paste. One step only:
`node shared/js/safarirun.js engine pictures` (engine, mouse, smoke, talk, pictures); one page's picture again:
`node shared/js/safarirun.js pictures --page neon`.

## By hand, afterwards

What no driver does as you do. The repo-root server must run (`python3 -m http.server 8765 --bind 127.0.0.1 --protocol HTTP/1.1
--directory /workspaces/css-energy`); for a worktree's build put `.claude/worktrees/<name>/` before the path.

- `http://localhost:8765/css-physics/out/safari.html`: drag a body all over the view, slowly and fast, and hold one still for a
  second. It should stay under the pointer. Again with the page zoomed (⌘+ twice, ⌘− twice).
- `http://localhost:8765/css-physics/out/talk.html`: the arrow keys through the steps, then a drag, then a click on a step's button.
- The styles pencil, neon and widgets while bodies move: anything that stays behind, flickers or is missing.

If something is wrong, the Safari version (Safari > About) and a screen recording (⇧⌘5) are what an agent needs most.

## If it doesn't start

| It says | Do |
|---|---|
| `safaridriver at … unreachable` | The Terminal window with `safaridriver -p 4444` is closed, or it runs on another port |
| "already paired with another WebDriver session" | Stop safaridriver (Ctrl-C) and start it again |
| `didn't finish loading`, or Safari shows "can't connect" | VS Code isn't forwarding port 8765: its Ports panel, Add Port, 8765 |
| "frames will barely run", or a check that hangs | Bring the Safari window to the front; wake the display |
| "You must enable 'Allow remote automation'" | Step 2 above |
