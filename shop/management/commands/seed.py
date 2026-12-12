from django.core.management.base import BaseCommand
from shop.catalogue import SAMPLE_COLLECTIONS
from shop.models import Brand, Product


class Command(BaseCommand):
    help = "Create example sellers and products without overwriting edits"

    def handle(self, **opts):
        for code, name in [("cy", "CY Uniform"), ("mg", "Memoire Gift")]:
            Brand.objects.get_or_create(code=code, defaults={"seller": name})
        products = [
            (
                "Contrast work shirt",
                "Workwear",
                "Short sleeves, ivory piping and an easy-care finish.",
                "Navy,Black",
                4800,
            ),
            (
                "Everyday polo",
                "Polos",
                "Cotton piqué with a ribbed collar and a regular fit.",
                "Forest,Navy",
                3200,
            ),
            (
                "Oxford shirt",
                "Corporate",
                "Long sleeves and a button-down collar for front-of-house teams.",
                "Sky,White",
                5500,
            ),
            (
                "Workshop jacket",
                "Workwear",
                "Twill jacket with contrast shoulders and chest pockets.",
                "Charcoal,Navy",
                8500,
            ),
            (
                "Travel tumbler",
                "Drinkware",
                "Insulated steel tumbler with a travel lid. 500 ml.",
                "Sage,Black",
                2400,
            ),
            (
                "Canvas tote",
                "Bags",
                "Cotton canvas with contrasting handles.",
                "Natural,Black",
                1200,
            ),
            (
                "Notebook and pen",
                "Stationery",
                "A5 hardcover notebook with a matching pen.",
                "Clay,Navy",
                1800,
            ),
            (
                "Welcome gift kit",
                "Gift sets",
                "A tumbler, notebook and pen packed in a presentation box.",
                "Forest,Black",
                6800,
            ),
        ]
        for i, (name, cat, desc, colours, price) in enumerate(products):
            code = "cy" if i < 4 else "mg"
            Product.objects.get_or_create(
                sku=code + "-" + str(101 + i),
                defaults=dict(
                    brand_id=code,
                    name=name,
                    category=cat,
                    collections=SAMPLE_COLLECTIONS[code + "-" + str(101 + i)],
                    description=desc,
                    colours=colours,
                    price=price,
                    image="item" + str(i),
                    finishes=(
                        "Embroidery,Screen print,Plain" if i < 4 else "Logo print,Plain"
                    ),
                    sizes="S,M,L,XL,2XL" if i < 4 else "",
                    components="Tumbler,Notebook,Pen,Box" if i == 7 else "",
                ),
            )
        self.stdout.write(
            "Sample catalogue ready. Validate all listings before launch."
        )
