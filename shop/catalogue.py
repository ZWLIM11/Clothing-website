"""Catalogue metadata shared by the storefront and sample data."""

SAMPLE_COLLECTIONS = {
    "cy-101": "Team uniforms, Front of house",
    "cy-102": "Team uniforms, Events",
    "cy-103": "Front of house, Office teams",
    "cy-104": "Industrial teams",
    "mg-105": "Client gifts, Onboarding, Events",
    "mg-106": "Events, Everyday essentials",
    "mg-107": "Client gifts, Onboarding, Everyday essentials",
    "mg-108": "Onboarding, Client gifts",
}

CATALOGUE_SORTS = (
    ("recommended", "Recommended"),
    ("price-low", "Price: low to high"),
    ("price-high", "Price: high to low"),
    ("name", "Name: A to Z"),
    ("newest", "Recently added"),
)


def quantity_or_none(value, ceiling):
    if (
        value
        and value.isascii()
        and value.isdigit()
        and len(value) <= len(str(ceiling))
    ):
        number = int(value)
        if 0 <= number <= ceiling:
            return number
    return None
