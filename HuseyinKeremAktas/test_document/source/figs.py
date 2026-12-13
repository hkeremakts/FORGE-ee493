"""Test setup figures for the object detection section of the Test Document."""
import math
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, FancyBboxPatch

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
TEXT, TEXT2, GRID, LIGHT = "#191919", "#666666", "#e6e6e6", "#f3f3f3"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5, "text.color": TEXT,
                     "axes.edgecolor": "#cccccc", "xtick.color": TEXT2, "ytick.color": TEXT2,
                     "axes.labelcolor": TEXT2})

HFOV, VFOV = 53.5, 41.4   # OV5647, the camera used in the test, full-view mode scaled to 640x480
H_CAM = 0.23              # camera height in the test (m)
# OD-1 as recorded: mean bearing of the label centre (deg) at 1..6 m, None = not recorded (results/module_test/tables.md)
LEFT = [-20.5, -20.5, -19.0, -16.8, -15.8, None]
RIGHT = [18.7, 15.4, 13.5, 12.0, None, None]

# ---------------- Figure 1: top view ----------------
fig, ax = plt.subplots(figsize=(7.2, 6.4))
R = 8.0
# field of view wedge
a = math.radians(HFOV / 2)
ax.add_patch(Polygon([(0, 0), (-R * math.sin(a), R * math.cos(a)), (R * math.sin(a), R * math.cos(a))],
                     closed=True, color="#eef4fc", zorder=0))
for s in (-1, 1):
    ax.plot([0, s * R * math.sin(a)], [0, R * math.cos(a)], color="#9cc3ef", lw=1, ls="--", zorder=1)
ax.text(1.55, 1.6, f"FOV edge\n±{HFOV/2:.1f}°", ha="left", fontsize=8, color=TEXT2)
# distance arcs
for d in range(1, 7):
    th = [math.radians(t) for t in range(-35, 36)]
    ax.plot([d * math.sin(t) for t in th], [d * math.cos(t) for t in th], color=GRID, lw=1, zorder=1)
    ax.text(d * math.sin(math.radians(-33)) - 0.05, d * math.cos(math.radians(-33)), f"{d} m",
            ha="right", va="center", fontsize=8, color=TEXT2)
# bearing rays and OD-1 positions
for b in (-25, 0, 25):
    t = math.radians(b)
    ax.plot([0, 6.3 * math.sin(t)], [0, 6.3 * math.cos(t)], color="#bbbbbb", lw=0.8, zorder=1)
    ax.text(6.55 * math.sin(t), 6.55 * math.cos(t), f"θ = {b:+d}°" if b else "θ = 0°", ha="center",
            fontsize=8.5, color=TEXT)
for d in range(1, 7):
    for b, real in ((-25, LEFT[d - 1]), (0, 0), (25, RIGHT[d - 1])):
        t = math.radians(b if real is None else real)
        ax.scatter(d * math.sin(t), d * math.cos(t), s=34, color="white" if real is None else BLUE, zorder=4,
                   edgecolor="#999999" if real is None else "white", linewidth=1.2)
    for b in (-15, 0, 15):                               # OD-8 marks (RC car)
        t = math.radians(b)
        ax.scatter(d * math.sin(t), d * math.cos(t), s=120, facecolor="none", edgecolor="#8e44ad", marker="D", linewidth=1.3, zorder=5)
# OD-4 walking path at 4 m
ax.annotate("", xy=(1.5, 4.0), xytext=(-1.5, 4.0),
            arrowprops=dict(arrowstyle="<->", color=ORANGE, lw=1.8), zorder=3)
for x in (-1.0, 1.0):
    ax.plot([x, x], [3.85, 4.15], color=ORANGE, lw=1.8, zorder=3)
ax.text(1.62, 4.0, "OD-4 walking\npath", ha="left", va="center", fontsize=8, color=ORANGE)
# OD-3 occluder board 0.5 m in front of the 4 m position
ax.add_patch(Rectangle((-0.6, 3.45), 0.6, 0.08, color=AQUA, zorder=3))
ax.text(-0.3, 3.38, "OD-3 board", ha="center", va="top", fontsize=8, color="#00876c")
# camera
ax.add_patch(FancyBboxPatch((-0.18, -0.22), 0.36, 0.22, boxstyle="round,pad=0.02", color=TEXT, zorder=5))
ax.text(0.35, -0.1, "Robot camera (OV5647) at height h_cam,\noptical axis along θ = 0°, pitch 0°",
        ha="left", va="center", fontsize=8.5)
ax.scatter([], [], s=34, color=BLUE, label="OD-1 person, recorded (15)")
ax.scatter([], [], s=34, color="white", edgecolor="#999999", label="OD-1 person, planned, not recorded (3)")
ax.scatter([], [], s=90, facecolor="none", edgecolor="#8e44ad", marker="D", label="OD-8 RC car marks (18)")
ax.legend(loc="lower left", frameon=False, fontsize=8)
ax.set_xlim(-3.9, 3.9)
ax.set_ylim(-1.5, 7.0)
ax.set_aspect("equal")
ax.set_xlabel("Lateral position x (m)")
ax.set_ylabel("Distance along optical axis y (m)")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "fig_topview.png", dpi=220, facecolor="white")
plt.close(fig)

# ---------------- Figure 2: side view ----------------
fig, ax = plt.subplots(figsize=(7.2, 3.3))
v = math.radians(VFOV / 2)
xmax = 4.6
ax.add_patch(Polygon([(0, H_CAM), (xmax, H_CAM + xmax * math.tan(v)), (xmax, 0), (H_CAM / math.tan(v), 0)],
                     closed=True, color="#eef4fc", zorder=0))
ax.plot([0, xmax], [H_CAM, H_CAM + xmax * math.tan(v)], color="#9cc3ef", ls="--", lw=1)
ax.plot([0, H_CAM / math.tan(v)], [H_CAM, 0], color="#9cc3ef", ls="--", lw=1)
ax.axhline(0, color="#999999", lw=1)
labels = {1: "legs only", 2: "hips + legs", 3: "torso + legs", 4: "whole person"}
for d in (1, 2, 3, 4):
    top = H_CAM + d * math.tan(v)
    vis = min(top, 1.75)
    ax.add_patch(Rectangle((d - 0.11, 0), 0.22, 1.75, color="#dddddd", zorder=1))
    ax.add_patch(Rectangle((d - 0.11, 0), 0.22, vis, color=BLUE, zorder=2))
    ax.text(d, 1.86, labels[d], ha="center", fontsize=8.5)
    ax.text(d + 0.15, min(top, 1.75) - 0.02, f"{top:.2f} m" if top < 1.75 else "≥ 1.75 m",
            fontsize=7.5, color=TEXT2, va="top")
ax.add_patch(FancyBboxPatch((-0.12, H_CAM - 0.06), 0.18, 0.12, boxstyle="round,pad=0.01", color=TEXT, zorder=5))
ax.annotate("", xy=(-0.2, H_CAM), xytext=(-0.2, 0), arrowprops=dict(arrowstyle="<->", color=TEXT2, lw=1))
ax.text(-0.25, H_CAM / 2, "h_cam", ha="right", va="center", fontsize=8, color=TEXT2)
ax.text(3.45, 0.3, f"camera view\n(VFOV {VFOV}°)", fontsize=8, color="#4f8fd6", ha="center")
ax.set_xlim(-0.8, xmax)
ax.set_ylim(0, 2.15)
ax.set_xlabel("Distance d from camera (m)")
ax.set_ylabel("Height (m)")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "fig_sideview.png", dpi=220, facecolor="white")
plt.close(fig)
print("ok")
