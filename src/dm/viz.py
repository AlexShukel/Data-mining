"""Plot style shared by the notebooks: fixed categorical palette, thin marks, recessive grid."""
from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

# Categorical slots in fixed order (never cycled past the list: fold extra series into "Other").
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
HUB, CAMPAIGN, OTHER = PALETTE[0], PALETTE[1], "#9a9a94"
# One-hue sequential ramp (blue 100 -> 700) for magnitude encodings such as heatmaps.
SEQ_CMAP = LinearSegmentedColormap.from_list(
    "blues_dm", ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
)
SURFACE = "#fcfcfb"


def use_style() -> None:
    mpl.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "axes.prop_cycle": mpl.cycler(color=PALETTE),
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": "#e4e4e0",
            "grid.linewidth": 0.6,
            "axes.axisbelow": True,
            "lines.linewidth": 1.6,
            "lines.markersize": 5,
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "legend.frameon": False,
            "figure.dpi": 110,
        }
    )


def label_end(ax, x, y, text, color, dx=0.4):
    """Direct label at the last point of a line instead of a crowded legend."""
    ax.annotate(text, (x, y), xytext=(dx, 0), textcoords="offset points", va="center",
                fontsize=9, color=color)


def thousands(ax, axis="y"):
    fmt = mpl.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", " "))
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def show():
    plt.tight_layout()
    plt.show()
