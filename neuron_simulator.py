"""
NEURON LAB - an interactive Leaky Integrate-and-Fire (LIF) neuron simulator

Run it:
    python neuron_simulator.py            -> opens the interactive window
    python neuron_simulator.py console    -> prints the model's numbers (build step 1)

Only uses Python's standard library (tkinter), so nothing to install.

The model (one equation!):
    dV/dt = -(V - V_rest) * leak + I
  * V     membrane potential (mV)
  * leak  how fast the membrane "forgets" its charge (1 / time constant)
  * I     injected current (here in mV/ms, i.e. already multiplied by resistance)
When V reaches the threshold the neuron SPIKES, V resets, and the neuron is
briefly refractory (cannot fire again for a few milliseconds).

Controls
    SPACE (hold) or mouse click (hold)  inject current
    UP / DOWN       input strength
    LEFT / RIGHT    spike threshold
    W / S           leak
    N noise   P pause   R reset   H help
    (the three sliders at the bottom can also be dragged with the mouse)
"""

import math
import random
import sys
import time
import tkinter as tk
from collections import deque

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
WIDTH, HEIGHT = 980, 640
FRAME_MS = 16                 # ~60 frames per second
DT = 1.0                      # simulation time step (ms)

V_REST = -70.0                # resting potential (mV)
V_RESET = -75.0               # potential right after a spike (mV)
V_PEAK = 30.0                 # drawn height of a spike (mV)
REFRACTORY_MS = 5             # dead time after a spike (ms)
NOISE_SIGMA = 0.6             # strength of random background input
TRACE_MS = 600                # how much history the scrolling trace shows

# Colors: dark background, bright glowing accents
BG = "#05060f"
PANEL = "#0a0d1f"
PANEL_EDGE = "#1c2347"
GRID = "#141a38"
TEXT = "#c9d3ff"
DIM_TEXT = "#5d6aa8"
CYAN = "#3df5ff"
YELLOW = "#fff36b"
PINK = "#ff4fa3"
ORANGE = "#ffa43d"
GREEN = "#5dff9a"

# Layout of the drawing
NEURON_X, NEURON_Y, NEURON_R = 225, 205, 52
TR_L, TR_R, TR_T, TR_B = 440, 945, 60, 300          # voltage trace panel
CU_T, CU_B = 318, 372                               # input-current strip
V_TOP, V_BOTTOM = 40.0, -90.0                       # voltage range shown
MAX_STRENGTH = 6.0

SLIDER_Y = 552
SLIDER_W = 240
SLIDERS = [
    {"key": "strength", "label": "INPUT STRENGTH", "min": 0.5, "max": MAX_STRENGTH,
     "x": 50, "color": ORANGE},
    {"key": "threshold", "label": "SPIKE THRESHOLD", "min": -60.0, "max": -40.0,
     "x": 370, "color": PINK},
    {"key": "leak", "label": "LEAK", "min": 0.01, "max": 0.15,
     "x": 690, "color": GREEN},
]


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def clamp(value, low, high):
    return max(low, min(high, value))


def blend(color1, color2, fraction):
    """Mix two '#rrggbb' colors. fraction=0 -> color1, fraction=1 -> color2."""
    fraction = clamp(fraction, 0.0, 1.0)
    a = [int(color1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color2[i:i + 2], 16) for i in (1, 3, 5)]
    mixed = [int(a[i] + (b[i] - a[i]) * fraction) for i in range(3)]
    return "#%02x%02x%02x" % tuple(mixed)


def v_to_y(v):
    """Convert a voltage (mV) into a y pixel inside the trace panel."""
    fraction = (V_TOP - v) / (V_TOP - V_BOTTOM)
    return TR_T + fraction * (TR_B - TR_T)


# --------------------------------------------------------------------------
# The neuron model (no graphics in this section)
# --------------------------------------------------------------------------
def reset_dynamics(state):
    """Put the neuron back to rest and clear all recordings."""
    state["v"] = V_REST
    state["refractory"] = 0
    state["t"] = 0.0
    state["accum"] = 0.0
    state["spike_count"] = 0
    state["spike_times"] = deque()
    state["trace_v"] = deque([V_REST] * TRACE_MS, maxlen=TRACE_MS)
    state["trace_i"] = deque([0.0] * TRACE_MS, maxlen=TRACE_MS)
    state["trace_spike"] = deque([False] * TRACE_MS, maxlen=TRACE_MS)
    state["flash"] = 0.0
    state["ripples"] = []


def make_state():
    """One dictionary holds everything about the simulation."""
    state = {
        "params": {"threshold": -50.0, "leak": 0.05, "strength": 2.0},
        "noise": False,
        "paused": False,
        "screen": "title",          # "title" or "sim"
        "mouse_down": False,
        "space_down": False,
        "release_job": None,
        "drag": None,               # name of the slider being dragged
        "root": None,
        "last_time": time.time(),
    }
    reset_dynamics(state)
    return state


def step_neuron(state, injecting):
    """Advance the neuron by one time step of DT ms.

    Returns (voltage to display, injected current, did it spike?)
    """
    p = state["params"]
    injected = p["strength"] if injecting else 0.0
    total_current = injected
    if state["noise"]:
        total_current += random.gauss(0, NOISE_SIGMA)

    v = state["v"]
    spiked = False

    if state["refractory"] > 0:
        # Just after a spike the neuron is clamped near the reset value.
        state["refractory"] -= 1
        v = V_RESET
        shown = v
    else:
        # Euler step of dV/dt = -(V - V_rest) * leak + I
        v += (-(v - V_REST) * p["leak"] + total_current) * DT
        shown = v
        if v >= p["threshold"]:
            spiked = True
            shown = V_PEAK                  # draw the spike's peak
            v = V_RESET
            state["refractory"] = REFRACTORY_MS

    state["v"] = v
    return shown, injected, spiked


def advance(state, n_steps):
    """Run the model for n_steps milliseconds and record the results."""
    injecting = state["mouse_down"] or state["space_down"]
    for _ in range(n_steps):
        shown, injected, spiked = step_neuron(state, injecting)
        state["t"] += DT
        state["trace_v"].append(shown)
        state["trace_i"].append(injected)
        state["trace_spike"].append(spiked)
        if spiked:
            state["spike_count"] += 1
            state["spike_times"].append(state["t"])
            state["flash"] = 1.0
            state["ripples"].append(NEURON_R)

    # Forget spikes older than one second (for the firing-rate readout)
    while state["spike_times"] and state["t"] - state["spike_times"][0] > 1000:
        state["spike_times"].popleft()


def firing_rate(state):
    """Spikes per second over the last second of simulated time."""
    window_ms = max(min(state["t"], 1000.0), 200.0)
    return len(state["spike_times"]) / window_ms * 1000.0


def rheobase(state):
    """Smallest steady current that can ever make the neuron fire."""
    p = state["params"]
    return p["leak"] * (p["threshold"] - V_REST)


# --------------------------------------------------------------------------
# Drawing
# --------------------------------------------------------------------------
# Fixed random-looking dendrite branches around the cell body: (angle, length)
DENDRITES = [(20, 95), (65, 80), (110, 100), (155, 85), (200, 100),
             (245, 80), (290, 95), (335, 85)]


def draw_glow_text(canvas, x, y, text, size, color, anchor="center"):
    """Text with a soft glow made from a few dim copies behind it."""
    dim = blend(BG, color, 0.30)
    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2), (-2, 2), (2, -2)):
        canvas.create_text(x + dx, y + dy, text=text, fill=dim, anchor=anchor,
                           font=("Helvetica", size, "bold"))
    canvas.create_text(x, y, text=text, fill=color, anchor=anchor,
                       font=("Helvetica", size, "bold"))


def draw_neuron(canvas, state):
    p = state["params"]
    progress = clamp((state["v"] - V_REST) / (p["threshold"] - V_REST), 0, 1)
    brightness = max(state["flash"], progress * 0.5)

    # Outer glow: stacked circles that fade away from the cell
    for i in range(12, 0, -1):
        r = NEURON_R + i * 7
        color = blend(BG, YELLOW, brightness * (1 - i / 13.0) * 0.55)
        canvas.create_oval(NEURON_X - r, NEURON_Y - r, NEURON_X + r, NEURON_Y + r,
                           fill=color, outline="")

    # Expanding rings, one per spike
    for r in state["ripples"]:
        fade = 1 - (r - NEURON_R) / 110.0
        canvas.create_oval(NEURON_X - r, NEURON_Y - r, NEURON_X + r, NEURON_Y + r,
                           outline=blend(BG, YELLOW, fade), width=2)

    # Dendrites (two-pronged branches) light up with the cell
    branch_color = blend("#26346b", YELLOW, brightness)
    for angle, length in DENDRITES:
        a = math.radians(angle)
        x1 = NEURON_X + math.cos(a) * NEURON_R * 0.9
        y1 = NEURON_Y - math.sin(a) * NEURON_R * 0.9
        x2 = NEURON_X + math.cos(a) * (NEURON_R + length * 0.55)
        y2 = NEURON_Y - math.sin(a) * (NEURON_R + length * 0.55)
        canvas.create_line(x1, y1, x2, y2, fill=branch_color, width=3, capstyle="round")
        for fork in (-0.5, 0.5):
            b = a + fork
            x3 = x2 + math.cos(b) * length * 0.45
            y3 = y2 - math.sin(b) * length * 0.45
            canvas.create_line(x2, y2, x3, y3, fill=branch_color, width=2, capstyle="round")

    # Cell body
    canvas.create_oval(NEURON_X - NEURON_R, NEURON_Y - NEURON_R,
                       NEURON_X + NEURON_R, NEURON_Y + NEURON_R,
                       fill=blend("#16224d", "#fffbd0", brightness),
                       outline=blend("#3b5bdb", "#ffffff", brightness), width=3)
    canvas.create_text(NEURON_X, NEURON_Y, text="%.1f mV" % state["v"],
                       fill=blend(TEXT, "#201a00", state["flash"]),
                       font=("Courier New", 13, "bold"))


def draw_trace(canvas, state):
    p = state["params"]
    canvas.create_rectangle(TR_L, TR_T, TR_R, TR_B, fill=PANEL, outline=PANEL_EDGE, width=2)
    canvas.create_text(TR_L, TR_T - 16, text="MEMBRANE POTENTIAL", anchor="w",
                       fill=CYAN, font=("Helvetica", 11, "bold"))

    # Horizontal grid lines with voltage labels
    for v in (-80, -60, -40, -20, 0, 20):
        y = v_to_y(v)
        canvas.create_line(TR_L, y, TR_R, y, fill=GRID)
        canvas.create_text(TR_L - 8, y, text=str(v), anchor="e", fill=DIM_TEXT,
                           font=("Courier New", 9))
    canvas.create_text(TR_L - 8, TR_T - 16, text="mV", anchor="e", fill=DIM_TEXT,
                       font=("Courier New", 9))

    # Resting potential and threshold lines
    y_rest = v_to_y(V_REST)
    canvas.create_line(TR_L, y_rest, TR_R, y_rest, fill="#2b4aa0", dash=(4, 6))
    canvas.create_text(TR_R - 6, y_rest + 10, text="rest", anchor="e",
                       fill="#4a6ad0", font=("Helvetica", 9))
    y_thr = v_to_y(p["threshold"])
    canvas.create_line(TR_L, y_thr, TR_R, y_thr, fill=PINK, dash=(8, 5), width=2)
    canvas.create_text(TR_R - 6, y_thr - 10, text="threshold", anchor="e",
                       fill=PINK, font=("Helvetica", 9, "bold"))

    # The voltage trace itself: a dim fat line under a bright thin line = glow
    x_step = (TR_R - TR_L) / (TRACE_MS - 1)
    points = []
    for index, v in enumerate(state["trace_v"]):
        points.extend((TR_L + index * x_step, v_to_y(v)))
    canvas.create_line(*points, fill=blend(PANEL, CYAN, 0.25), width=7, capstyle="round")
    canvas.create_line(*points, fill=CYAN, width=2, capstyle="round")

    # Yellow dot above every spike
    for index, spiked in enumerate(state["trace_spike"]):
        if spiked:
            x = TR_L + index * x_step
            y = v_to_y(V_PEAK)
            canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=YELLOW, outline="")

    # Input current strip
    canvas.create_rectangle(TR_L, CU_T, TR_R, CU_B, fill=PANEL, outline=PANEL_EDGE, width=2)
    canvas.create_text(TR_L, CU_T - 10, text="INJECTED CURRENT", anchor="w",
                       fill=ORANGE, font=("Helvetica", 10, "bold"))
    points = []
    for index, i in enumerate(state["trace_i"]):
        y = CU_B - 4 - (i / MAX_STRENGTH) * (CU_B - CU_T - 10)
        points.extend((TR_L + index * x_step, y))
    canvas.create_line(*points, fill=ORANGE, width=2)

    canvas.create_text(TR_L, CU_B + 12, text="-%d ms" % TRACE_MS, anchor="w",
                       fill=DIM_TEXT, font=("Courier New", 9))
    canvas.create_text(TR_R, CU_B + 12, text="now", anchor="e",
                       fill=DIM_TEXT, font=("Courier New", 9))


def draw_stats(canvas, state):
    injecting = state["mouse_down"] or state["space_down"]
    if state["paused"]:
        status, color = "PAUSED", DIM_TEXT
    elif state["flash"] > 0.5:
        status, color = "SPIKE!", YELLOW
    elif state["refractory"] > 0:
        status, color = "refractory", PINK
    elif injecting:
        status, color = "stimulating...", ORANGE
    else:
        status, color = "resting", GREEN

    rows = [
        ("SPIKES", "%d" % state["spike_count"], YELLOW),
        ("RATE", "%.0f Hz" % firing_rate(state), CYAN),
        ("TIME", "%.1f s" % (state["t"] / 1000.0), TEXT),
        ("NOISE", "ON" if state["noise"] else "off", ORANGE if state["noise"] else DIM_TEXT),
        ("MIN CURRENT TO FIRE", "%.2f mV/ms" % rheobase(state), PINK),
    ]
    y = 345
    canvas.create_text(30, 335, text=status, anchor="w", fill=color,
                       font=("Helvetica", 15, "bold"))
    for label, value, value_color in rows:
        y += 22
        canvas.create_text(30, y, text=label, anchor="w", fill=DIM_TEXT,
                           font=("Courier New", 11))
        canvas.create_text(250, y, text=value, anchor="e", fill=value_color,
                           font=("Courier New", 12, "bold"))


def slider_value_text(key, params):
    if key == "strength":
        return "%.2f mV/ms" % params["strength"]
    if key == "threshold":
        return "%.0f mV" % params["threshold"]
    return "%.3f /ms   (time constant %.0f ms)" % (params["leak"], 1.0 / params["leak"])


def draw_sliders(canvas, state):
    canvas.create_rectangle(20, 470, WIDTH - 20, 590, fill=PANEL, outline=PANEL_EDGE, width=2)
    for slider in SLIDERS:
        key, x0, color = slider["key"], slider["x"], slider["color"]
        value = state["params"][key]
        fraction = (value - slider["min"]) / (slider["max"] - slider["min"])
        knob_x = x0 + fraction * SLIDER_W

        canvas.create_text(x0, 495, text=slider["label"], anchor="w", fill=color,
                           font=("Helvetica", 11, "bold"))
        canvas.create_text(x0, 517, text=slider_value_text(key, state["params"]), anchor="w",
                           fill=TEXT, font=("Courier New", 11))
        canvas.create_line(x0, SLIDER_Y, x0 + SLIDER_W, SLIDER_Y, fill="#202a58",
                           width=6, capstyle="round")
        canvas.create_line(x0, SLIDER_Y, knob_x, SLIDER_Y, fill=blend(PANEL, color, 0.6),
                           width=6, capstyle="round")
        canvas.create_oval(knob_x - 13, SLIDER_Y - 13, knob_x + 13, SLIDER_Y + 13,
                           fill=blend(PANEL, color, 0.25), outline="")
        canvas.create_oval(knob_x - 8, SLIDER_Y - 8, knob_x + 8, SLIDER_Y + 8,
                           fill=color, outline="white")


def draw_sim(canvas, state):
    canvas.create_text(30, 22, text="NEURON LAB", anchor="w", fill=CYAN,
                       font=("Helvetica", 20, "bold"))
    canvas.create_text(30, 46, text="Leaky Integrate-and-Fire model", anchor="w",
                       fill=DIM_TEXT, font=("Helvetica", 11))
    draw_neuron(canvas, state)
    draw_trace(canvas, state)
    draw_stats(canvas, state)
    draw_sliders(canvas, state)
    canvas.create_text(WIDTH // 2, 616,
                       text="SPACE / click = inject    UP/DOWN strength    LEFT/RIGHT threshold"
                            "    W/S leak    N noise    P pause    R reset    H help",
                       fill=DIM_TEXT, font=("Courier New", 10))


def draw_title(canvas, state):
    pulse = (math.sin(time.time() * 3) + 1) / 2
    # A decorative glowing neuron behind the title
    for i in range(14, 0, -1):
        r = 40 + i * 12
        canvas.create_oval(WIDTH // 2 - r, 150 - r, WIDTH // 2 + r, 150 + r,
                           fill=blend(BG, CYAN, (1 - i / 15.0) * (0.10 + 0.12 * pulse)),
                           outline="")
    draw_glow_text(canvas, WIDTH // 2, 130, "NEURON LAB", 54, CYAN)
    canvas.create_text(WIDTH // 2, 185, text="a leaky integrate-and-fire neuron you can poke",
                       fill=TEXT, font=("Helvetica", 16))

    lines = [
        ("SPACE / mouse click (hold)", "inject current - watch the voltage climb"),
        ("UP / DOWN", "input strength"),
        ("LEFT / RIGHT", "spike threshold"),
        ("W / S", "leak (how fast the membrane forgets)"),
        ("N", "background noise on/off"),
        ("P  R  H", "pause, reset, this screen"),
    ]
    y = 260
    for keys, meaning in lines:
        canvas.create_text(WIDTH // 2 - 20, y, text=keys, anchor="e", fill=YELLOW,
                           font=("Courier New", 14, "bold"))
        canvas.create_text(WIDTH // 2 + 10, y, text=meaning, anchor="w", fill=TEXT,
                           font=("Helvetica", 14))
        y += 36

    canvas.create_text(WIDTH // 2, 505,
                       text="Try it: with a tiny input the neuron never fires. Why?\n"
                            "(Hint: look at 'MIN CURRENT TO FIRE'.)",
                       fill=DIM_TEXT, font=("Helvetica", 12), justify="center")
    if int(time.time() * 2) % 2 == 0:
        draw_glow_text(canvas, WIDTH // 2, 575, "press any key or click to begin", 16, GREEN)


def draw(canvas, state):
    canvas.delete("all")
    if state["screen"] == "title":
        draw_title(canvas, state)
    else:
        draw_sim(canvas, state)


# --------------------------------------------------------------------------
# User interaction
# --------------------------------------------------------------------------
def change_param(state, key, delta):
    for slider in SLIDERS:
        if slider["key"] == key:
            new_value = state["params"][key] + delta
            state["params"][key] = clamp(new_value, slider["min"], slider["max"])


def set_slider_from_mouse(state, slider, mouse_x):
    fraction = clamp((mouse_x - slider["x"]) / SLIDER_W, 0.0, 1.0)
    state["params"][slider["key"]] = slider["min"] + fraction * (slider["max"] - slider["min"])


def slider_at(x, y):
    """Which slider (if any) is under the mouse?"""
    if abs(y - SLIDER_Y) <= 20:
        for slider in SLIDERS:
            if slider["x"] - 14 <= x <= slider["x"] + SLIDER_W + 14:
                return slider
    return None


def on_mouse_down(event, state):
    if state["screen"] == "title":
        state["screen"] = "sim"
        return
    slider = slider_at(event.x, event.y)
    if slider:
        state["drag"] = slider["key"]
        set_slider_from_mouse(state, slider, event.x)
    else:
        state["mouse_down"] = True


def on_mouse_drag(event, state):
    if state["drag"]:
        for slider in SLIDERS:
            if slider["key"] == state["drag"]:
                set_slider_from_mouse(state, slider, event.x)


def on_mouse_up(event, state):
    state["mouse_down"] = False
    state["drag"] = None


def release_space(state):
    state["space_down"] = False
    state["release_job"] = None


def on_key_press(event, state):
    key = event.keysym.lower()
    if state["screen"] == "title":
        state["screen"] = "sim"
        return

    if key == "space":
        # Some systems send fake release/press pairs while a key is held;
        # cancelling the pending release keeps the current smooth.
        if state["release_job"] is not None:
            state["root"].after_cancel(state["release_job"])
            state["release_job"] = None
        state["space_down"] = True
    elif key == "up":
        change_param(state, "strength", +0.25)
    elif key == "down":
        change_param(state, "strength", -0.25)
    elif key == "right":
        change_param(state, "threshold", +1.0)
    elif key == "left":
        change_param(state, "threshold", -1.0)
    elif key == "w":
        change_param(state, "leak", +0.005)
    elif key == "s":
        change_param(state, "leak", -0.005)
    elif key == "n":
        state["noise"] = not state["noise"]
    elif key == "p":
        state["paused"] = not state["paused"]
    elif key == "r":
        reset_dynamics(state)
    elif key == "h":
        state["screen"] = "title"


def on_key_release(event, state):
    if event.keysym.lower() == "space":
        state["release_job"] = state["root"].after(40, lambda: release_space(state))


# --------------------------------------------------------------------------
# Main animation loop
# --------------------------------------------------------------------------
def tick(canvas, state):
    now = time.time()
    elapsed_ms = (now - state["last_time"]) * 1000.0
    state["last_time"] = now

    if state["screen"] == "sim" and not state["paused"]:
        # Run the model in real time: 1 simulated ms per real ms
        state["accum"] += min(elapsed_ms, 50.0)
        steps = int(state["accum"])
        state["accum"] -= steps
        advance(state, steps)

    # Visual effects fade / grow every frame
    state["flash"] *= 0.90
    state["ripples"] = [r + 5 for r in state["ripples"] if r < NEURON_R + 110]

    draw(canvas, state)
    canvas.after(FRAME_MS, lambda: tick(canvas, state))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "console":
        console_demo()
        return

    root = tk.Tk()
    root.title("Neuron Lab - Leaky Integrate-and-Fire Simulator")
    root.resizable(False, False)
    canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg=BG, highlightthickness=0)
    canvas.pack()

    state = make_state()
    state["root"] = root

    canvas.bind("<Button-1>", lambda e: on_mouse_down(e, state))
    canvas.bind("<B1-Motion>", lambda e: on_mouse_drag(e, state))
    canvas.bind("<ButtonRelease-1>", lambda e: on_mouse_up(e, state))
    root.bind("<KeyPress>", lambda e: on_key_press(e, state))
    root.bind("<KeyRelease>", lambda e: on_key_release(e, state))
    root.focus_force()

    tick(canvas, state)
    root.mainloop()


# --------------------------------------------------------------------------
# Build step 1: run the model in the console, no graphics
# --------------------------------------------------------------------------
def console_demo():
    """Inject current from t=50 to t=250 ms and print what happens."""
    state = make_state()
    print("  t(ms)   I(mV/ms)   V(mV)")
    for t in range(300):
        injecting = 50 <= t < 250
        shown, injected, spiked = step_neuron(state, injecting)
        if t % 5 == 0 or spiked:
            marker = "  <-- SPIKE!" if spiked else ""
            print("%6d   %7.2f   %7.2f%s" % (t, injected, shown, marker))
        if spiked:
            state["spike_count"] += 1
    print("Total spikes:", state["spike_count"])


if __name__ == "__main__":
    main()
