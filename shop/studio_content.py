"""Public CY Uniform references and workflow guidance for the pilot."""

CY_RANGES = (
    {
        "key": "polo", "name": "Collared T-shirts", "image": "item1.jpg",
        "use": "Everyday teamwear", "alt": "Illustration of a dark green polo shirt",
        "description": "Polos for retail, service and event teams.",
        "url": "https://cyuniform.com.my/product-category/collar-t-shirt/",
    },
    {
        "key": "f1", "name": "F1 uniforms", "image": "item0.jpg",
        "use": "Corporate teams", "alt": "Illustration of a navy contrast work shirt",
        "description": "Structured work shirts for a coordinated team look.",
        "url": "https://cyuniform.com.my/product-category/f1-uniform/",
    },
    {
        "key": "crew", "name": "Round-neck T-shirts", "image": "crew-shirt.webp",
        "use": "Events and campaigns", "alt": "Illustration of an ivory crew-neck T-shirt",
        "description": "Crew-neck T-shirts for event crews and group orders.",
        "url": "https://cyuniform.com.my/product-category/round-neck-t-shirt/",
    },
    {
        "key": "workwear", "name": "Thumb® workwear", "image": "item3.jpg",
        "use": "Workplace uniforms", "alt": "Illustration of a charcoal work jacket",
        "description": "Browse CY Uniform’s published Thumb® apparel range.",
        "url": "https://cyuniform.com.my/product-category/thumb/",
    },
)

CY_BRANCHES = (
    ("KL headquarters", "D1-22A-G, Jalan Dutamas 1, Taman Dutamas, 43200 Cheras, Selangor",
     "03 9081 8198", "+60390818198", "60173084188"),
    ("Kuantan branch", "B-18, Jalan Semambu, Pusat Komersial Semambu, 25300 Kuantan, Pahang",
     "09 568 5077", "+6095685077", "60172201114"),
)

BRIEF_ITEMS = {
    "cy": ("Corporate shirt", "Collared T-shirt", "Round-neck T-shirt", "Work trousers",
           "Worker jacket", "Vest", "Coverall", "Apron", "Chef uniform", "Other"),
    "mg": ("Drinkware", "Bags", "Stationery", "Gift sets", "Other"),
}

BRIEF_FINISHES = {
    "cy": ("Embroidery", "DTF printing", "Silkscreen printing", "Sublimation printing"),
    "mg": ("Logo print",),
}

CY_TECHNIQUES = (
    ("Embroidery", "Stitched logos for collared shirts, workwear and other suitable fabrics."),
    ("DTF printing", "Transfer artwork with multiple colours or fine detail onto suitable garments."),
    ("Silkscreen printing", "A print option for repeating the same design across a batch."),
    ("Sublimation printing", "Useful for artwork that covers large areas of a suitable polyester garment."),
)

DEPARTMENT_GUIDANCE = {
    "sales": ("Turn a brief into a quote customers can approve.", "Record the enquiry source, confirm quantities and delivery, then issue the quotation.", ("art", "finance")),
    "art": ("Get each design approved before production.", "Upload the latest proof against its order line. Use the revision history to track requested changes.", ("plan",)),
    "finance": ("Clear payment terms before release.", "Record received payments and reconcile the deposit or credit decision before dispatch.", ("plan", "care")),
    "buy": ("Source missing garments or gift components.", "Open a purchase against an exact item variant and capture the supplier’s promised date.", ("stock",)),
    "stock": ("Receive and allocate the stock a project needs.", "Compare available units with demand, record receipts, and reserve the exact colour and size.", ("plan",)),
    "plan": ("Release orders that have cleared the production checks.", "Confirm the slot, delivery date and sample decision. Review proof, finance and stock before release.", ("make",)),
    "make": ("Track completed units and resolve rework.", "Open a released job, record completed quantities by line, and send finished units to inspection. Return repaired units for reinspection.", ("qc",)),
    "qc": ("Inspect finished units and record defects.", "Record passing and failing quantities separately. Put any failures back into production for rework.", ("make", "ship")),
    "ship": ("Pack and dispatch inspected units.", "Check quantities ready to ship, confirm the delivery details, and record tracking for each shipment.", ("care",)),
    "care": ("Confirm delivery and close the loop.", "Capture delivery evidence, resolve issues and close completed projects once balances are cleared.", ()),
    "manager": ("Review workload, deadlines and order value.", "Filter by overdue work, review quote approvals and check costings by seller.", ("sales", "finance")),
    "catalog": ("Keep the seller’s product options quotable.", "Review product images, valid finishes, size ranges, minimum quantities and prices before publishing.", ("sales",)),
    "audit": ("Review access and changes to the seller’s records.", "Check current grants and review event history by actor and order reference.", ()),
}
