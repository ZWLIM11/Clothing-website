"""Optional design specifications and clearly-labelled budget scenarios."""

from math import ceil
from django.db.models import F, Sum
from django.utils import timezone
from .models import Line

# Illustrative costs in sen. No effect on approved quotations or inventory.
RATES = {"Embroidery": 500, "Logo print": 250, "Screen print": 300, "Plain": 0}
PACK = {"Standard": 0, "Individual wrap": 150, "Presentation sleeve": 400}
SHIP = {"Collect": 0, "Local courier": 1800, "Interstate": 3500}
CAPACITY = {"cy": 100, "mg": 200}
CUTS = {
    "collar": ("Original", "Band collar", "Contrast collar"),
    "weave": ("Original", "Piqué", "Oxford", "Twill"),
    "sleeve": ("Original", "Short", "Long"),
    "piping": ("Original", "Ivory", "Copper", "Black"),
}
POSITION = {
    "dx": (-90, 90, 0),
    "dy": (-90, 90, 0),
    "scale": (50, 160, 100),
    "angle": (-45, 45, 0),
}


def scenario(product):
    code = product.brand_id
    backlog = (
        Line.objects.filter(
            order__brand_id=code,
            order__released=True,
            order__closed=False,
            order__cancelled=False,
            order__hold=False,
        ).aggregate(remaining=Sum(F("qty") - F("made")))["remaining"]
        or 0
    )
    return dict(
        rates=RATES,
        pack=PACK,
        ship=SHIP,
        capacity=CAPACITY[code],
        wait=ceil(backlog / CAPACITY[code]),
        today=timezone.localdate().isoformat(),
    )


def specification(product, d, finish):
    from .workflow import number, require

    options = {}
    labels = []
    if product.brand_id == "cy":
        for key, choices in CUTS.items():
            val = d.get(key, "Original")
            require(val in choices, "Check garment design.")
            if val != choices[0]:
                options[key] = val
                labels.append(key.title() + " · " + val)
    if finish != "Plain":
        for key, (low, high, default) in POSITION.items():
            val = number(d.get(key, default), low, high)
            if val != default:
                options[key] = val
        if any(k in options for k in POSITION):
            labels.append(
                "Preview offset (%d, %d) / 623 · %d%% · %d°"
                % tuple(options.get(k, v[2]) for k, v in POSITION.items())
            )
    for key, choices in [("pack", PACK), ("ship", SHIP)]:
        val = d.get(key, next(iter(choices)))
        require(val in choices, "Check packaging and delivery.")
        if val != next(iter(choices)):
            options[key] = val
            labels.append(val)
    if d.get("sample_request") == "yes":
        options["sample_request"] = "yes"
        labels.append("Request a physical sample before bulk production")
    return options, labels


def custom(options):
    return any(key in options for key in (*CUTS, "sample_request", "pack", "ship"))
