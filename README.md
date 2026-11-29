# Neuron Lab 🧠⚡

**An interactive leaky integrate-and-fire (LIF) neuron simulator, written in pure Python.**

Final project for *Code in Place* (Stanford University).

![Neuron Lab screenshot](screenshot.png)

Inject current into a virtual neuron and watch the membrane potential rise, cross the threshold, spike and reset in real time. The neuron glows and flashes on every spike while a scrolling voltage trace records what is happening.

## Features

- **Glowing neuron:** the cell brightens as the voltage approaches threshold, flashes on each spike and sends out an expanding ring.
- **Scrolling voltage trace:** the last 600 ms of membrane potential, with threshold and resting-potential lines and a marker on every spike.
- **Injected-current strip:** shows exactly when current is being applied, so cause and effect are easy to see.
- **Live readouts:** spike count, firing rate (Hz), elapsed time, current status (resting, stimulating, SPIKE!, refractory) and the minimum current needed to fire.
- **Adjustable parameters:** input strength, spike threshold and leak, via keyboard shortcuts or draggable sliders.
- **Background noise mode:** adds random input so the neuron can fire spontaneously, like real neurons.
- **Console mode:** run the model without graphics and print the numbers.
- **No dependencies:** uses only Python's standard library (`tkinter`).

## Controls

| Input | Action |
|---|---|
| Hold **SPACE** or **mouse click** | Inject current |
| **↑ / ↓** | Increase / decrease input strength |
| **← / →** | Lower / raise the spike threshold |
| **W / S** | Increase / decrease the leak |
| **N** | Toggle background noise |
| **P** | Pause / resume |
| **R** | Reset the neuron |
| **H** | Show the help screen |
| Bottom sliders | Drag with the mouse to change the same three parameters |

## How to run

You need Python 3 with `tkinter` (included with the standard installers from [python.org](https://www.python.org/downloads/)).

```bash
git clone https://github.com/YOUR-USERNAME/neuron-lab.git
cd neuron-lab
python neuron_simulator.py
```

On Mac or Linux, use `python3` instead of `python`.

To run only the model and print the numbers in the terminal (no window):

```bash
python neuron_simulator.py console
```

**Troubleshooting**

- `No module named tkinter` on Ubuntu/Debian: `sudo apt install python3-tk`
- The window opens but the keys do nothing: click once on the window to give it focus.
- `python` not recognised on Windows: reinstall Python with **Add Python to PATH** ticked, or try `py neuron_simulator.py`.

## The model

The neuron follows one equation, updated in 1 ms steps with Euler's method:

```
dV/dt = -(V - V_rest) × leak + I
```

| Symbol | Meaning | Value |
|---|---|---|
| `V` | membrane potential | starts at −70 mV |
| `V_rest` | resting potential | −70 mV |
| `leak` | how quickly the membrane forgets its charge (1 / time constant) | 0.05 per ms (adjustable) |
| `I` | injected current, in mV/ms | 2.0 (adjustable) |
| threshold | potential at which the neuron fires | −50 mV (adjustable) |

When `V` reaches the threshold the neuron **spikes**: the voltage is drawn at +30 mV, reset to −75 mV, and the neuron stays **refractory** (unable to fire) for 5 ms.

### Try this

With a steady input, the voltage levels off at `V_rest + I / leak`. The neuron only fires if that level is above the threshold, so the minimum current needed to fire is:

```
rheobase = leak × (threshold − V_rest)
```

With the default settings that is 1.0 mV/ms, and the simulator displays it live as **MIN CURRENT TO FIRE**. Turn the input strength below that value and the neuron stays silent, however long you hold SPACE. Raise it and the firing rate climbs.

## How it is built

Everything is in one file, `neuron_simulator.py`, organised in the order I built it:

1. **Model:** `step_neuron()` advances the neuron by one millisecond; `console_demo()` prints the result.
2. **Drawing:** `draw_neuron()`, `draw_trace()`, `draw_stats()` and `draw_sliders()`.
3. **Animation:** `tick()` runs about 60 frames per second and advances the model in real time.
4. **Interaction:** the `on_key_*` and `on_mouse_*` event handlers.
5. **Polish:** the dark glowing colour theme, labels and the title screen.

The model code does not depend on the graphics code, so it can be tested on its own.

## Ideas for the future

- A firing-rate vs. input-current (f–I) curve plot
- Two or more neurons connected by excitatory and inhibitory synapses
- A spike raster and firing-rate history
- Saving spike times to a CSV file

## Author

Built by **Sayantan Pramanik** as a final project for Code in Place, drawing on a background in neuroscience and Drosophila chronobiology.
