from django.db import models as m
from django.contrib.auth.models import User
from django.utils import timezone
import uuid


class StoredUpload(m.Model):
    name = m.CharField(primary_key=True, max_length=100)
    content = m.BinaryField()


BRANDS = [("cy", "CY Uniform"), ("mg", "Memoire Gift")]
ROLES = dict(
    sales="Sales & CRM",
    art="Artwork",
    finance="Finance",
    buy="Purchasing",
    stock="Warehouse",
    plan="Planning",
    make="Production",
    qc="Quality control",
    ship="Dispatch",
    care="Customer care",
    manager="Management",
    catalog="Catalogue",
    audit="Access & audit",
)


def private_path(obj, name):
    return "files/" + uuid.uuid4().hex + ".png"


def money(n):
    return f"RM {n//100:,}.{n%100:02d}" if n >= 0 else "-" + money(-n)


class Brand(m.Model):
    headline = m.CharField(max_length=42, blank=True, db_default="")
    subheading = m.CharField(max_length=42, blank=True, db_default="")
    introduction = m.CharField(max_length=150, blank=True, db_default="")
    accent = m.CharField(max_length=12, blank=True, db_default="")
    margin_floor = m.PositiveSmallIntegerField(
        default=0,
        help_text="Minimum estimated margin percentage before manager review; 0 disables",
    )
    code = m.CharField(primary_key=True, max_length=2, choices=BRANDS)
    seller = m.CharField(max_length=160)
    contact = m.CharField(max_length=300, blank=True)
    terms = m.TextField(
        default="Delivery is confirmed after approval and material allocation."
    )
    deposit = m.PositiveSmallIntegerField(default=50)
    whatsapp = m.CharField(max_length=20, blank=True)

    def __str__(self):
        return self.get_code_display()


class Grant(m.Model):
    user = m.ForeignKey(User, on_delete=m.CASCADE)
    brand = m.ForeignKey(Brand, on_delete=m.CASCADE)
    role = m.CharField(max_length=16, choices=list(ROLES.items()))

    class Meta:
        unique_together = ("user", "brand", "role")

    def __str__(self):
        return f"{self.user} / {self.brand} / {self.role}"


class Device(m.Model):
    user = m.OneToOneField(User, on_delete=m.CASCADE)
    secret = m.CharField(max_length=64)
    counter = m.BigIntegerField(default=-1)


class Product(m.Model):
    size_guide = m.TextField(
        blank=True, help_text="Measurements in centimetres or gift dimensions"
    )
    lead_time = m.CharField(max_length=160, blank=True)
    tiers = m.JSONField(
        default=dict,
        blank=True,
        help_text='Minimum quantity mapped to unit price in sen, e.g. {"100": 3000}',
    )
    brand = m.ForeignKey(Brand, on_delete=m.PROTECT)
    sku = m.SlugField(unique=True)
    name = m.CharField(max_length=100)
    category = m.CharField(max_length=60)
    collections = m.CharField(
        max_length=240,
        blank=True,
        help_text="Comma-separated use cases, such as Team uniforms or Onboarding",
    )
    description = m.TextField()
    image = m.CharField(max_length=64, default="placeholder")
    photo = m.ImageField(upload_to=private_path, blank=True)
    colours = m.CharField(max_length=200)
    finishes = m.CharField(max_length=200)
    sizes = m.CharField(max_length=160, blank=True)
    components = m.CharField(
        max_length=240,
        blank=True,
        help_text="Comma separated kit components, one of each",
    )
    minimum = m.PositiveIntegerField(default=1)
    price = m.PositiveIntegerField(help_text="Starting price in sen")
    active = m.BooleanField(default=True)
    instant = m.BooleanField(
        default=False, help_text="Fixed-price plain items only, no artwork"
    )

    def __str__(self):
        return self.sku + " " + self.name

    @property
    def picture(self):
        return (
            "/photo/" + str(self.pk) + "/"
            if self.photo
            else "/static/"
            + (
                self.image + ".jpg"
                if self.image != "placeholder"
                else "placeholder.svg"
            )
        )


class OrderQuerySet(m.QuerySet):
    def with_workflow(self):
        return self.select_related("brand", "owner").prefetch_related(
            "quotes", "payments", "lines__proofs", "lines__shipments"
        )


class Order(m.Model):
    followup_lane = m.CharField(max_length=20, default="inbox", db_default="inbox")
    referral = m.ForeignKey("Referral", null=True, on_delete=m.SET_NULL)
    objects = OrderQuerySet.as_manager()
    project = m.UUIDField(default=uuid.uuid4, db_index=True)
    next_followup = m.DateField(null=True)
    sales_note = m.TextField(blank=True)
    submission = m.UUIDField(default=uuid.uuid4, unique=True)
    id = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brand = m.ForeignKey(Brand, on_delete=m.PROTECT)
    buyer = m.ForeignKey(User, on_delete=m.PROTECT)
    company = m.CharField(max_length=120)
    address = m.TextField()
    deadline = m.DateField()
    brief = m.TextField(blank=True)
    source = m.CharField(max_length=60, default="Website")
    owner = m.ForeignKey(
        User, null=True, blank=True, on_delete=m.SET_NULL, related_name="assigned"
    )
    logo = m.ImageField(upload_to=private_path, blank=True)
    created = m.DateTimeField(auto_now_add=True)
    version = m.PositiveIntegerField(default=0)
    accepted = m.BooleanField(default=False)
    plain = m.BooleanField(default=False)
    cancelled = m.BooleanField(default=False)
    closed = m.BooleanField(default=False)
    credit = m.BooleanField(default=False)
    reserved = m.BooleanField(default=False)
    slot = m.CharField(max_length=160, blank=True)
    promised = m.DateField(null=True)
    sample = m.CharField(max_length=180, blank=True)
    released = m.BooleanField(default=False)
    hold = m.BooleanField(default=False)
    issue = m.TextField(blank=True)

    @property
    def ref(self):
        return self.brand_id.upper() + "-" + self.id.hex[:10].upper()

    def __str__(self):
        return self.ref

    @property
    def quote(self):
        return max(self.quotes.all(), key=lambda q: q.revision, default=None)

    @property
    def total(self):
        return self.quote.amount if self.quote else 0

    @property
    def paid(self):
        return sum(p.amount for p in self.payments.all())

    @property
    def balance(self):
        return self.total - self.paid

    @property
    def cleared(self):
        return self.accepted and (self.credit or self.paid >= self.quote.deposit)

    @property
    def approved(self):
        return self.plain or all(
            l.proof and l.proof.status == "approved" for l in self.lines.all()
        )

    @property
    def checks(self):
        return [
            ("Accepted quote", self.accepted, "sales"),
            ("Current proofs", self.approved, "art"),
            ("Payment terms", self.cleared, "finance"),
            ("Stock allocated", self.reserved, "stock"),
            (
                "Slot and sample decision",
                bool(self.slot and self.promised and self.sample),
                "plan",
            ),
        ]

    @property
    def ready(self):
        return all(v for _, v, _ in self.checks)

    @property
    def delivered(self):
        return all(l.delivered == l.qty for l in self.lines.all())

    @property
    def tasks(self):
        if self.closed or self.cancelled:
            return []
        if not self.accepted:
            return (
                ["manager", "sales"]
                if self.quote and not self.quote.reviewed
                else ["sales"]
            )
        a = []
        if self.issue:
            a += ["care", "qc", "sales"]
        if not self.released or self.hold:
            a += [r for _, v, r in self.checks if not v]
            if not self.reserved:
                a += ["buy"]
            a += ["plan"]
        else:
            for l in self.lines.all():
                if l.remaining or l.failed:
                    a += ["make"]
                if l.pending:
                    a += ["qc"]
                if l.packable:
                    a += ["ship"]
                if l.shipped > l.delivered:
                    a += ["care"]
            if self.balance:
                a += ["finance"]
            if self.delivered:
                a += ["care"]
        return list(dict.fromkeys(a))

    @property
    def status(self):
        if self.cancelled:
            return "Cancelled"
        if self.closed:
            return "Closed"
        if self.hold:
            return "On hold"
        if not self.accepted:
            return (
                ("Quote issued" if self.quote.reviewed else "Under review")
                if self.quote
                else "New enquiry"
            )
        if not self.released:
            return "Preparing order"
        if self.delivered:
            return "Delivered"
        ls = list(self.lines.all())
        if all(l.shipped == l.qty for l in ls):
            return "Dispatched"
        if any(l.shipped for l in ls):
            return "Part dispatched"
        if any(l.failed for l in ls):
            return "Rework"
        if any(l.pending for l in ls):
            return "Inspection"
        if any(l.packable for l in ls):
            return "Packing"
        return "In production"


class GuestContact(m.Model):
    """Private contact details. An enquiry never authenticates an email address."""

    order = m.OneToOneField(Order, on_delete=m.CASCADE, related_name="guest")
    name = m.CharField(max_length=90)
    phone = m.CharField(max_length=25)
    email = m.EmailField(blank=True)


class ProjectStory(m.Model):
    """Only explicitly approved public fields leave the staff workspace."""

    order = m.OneToOneField(Order, on_delete=m.PROTECT, related_name="story")
    headline = m.CharField(max_length=100)
    industry = m.CharField(max_length=60)
    summary = m.CharField(max_length=480)
    picture = m.ImageField(upload_to=private_path)
    published = m.BooleanField(default=False)
    approved_by = m.ForeignKey(User, on_delete=m.PROTECT)
    updated = m.DateTimeField(auto_now=True)


class CustomerReview(m.Model):
    order = m.OneToOneField(Order, on_delete=m.PROTECT, related_name="review")
    rating = m.PositiveSmallIntegerField()
    body = m.CharField(max_length=450)
    published = m.BooleanField(default=False)
    created = m.DateTimeField(auto_now_add=True)


class Line(m.Model):
    order = m.ForeignKey(Order, related_name="lines", on_delete=m.CASCADE)
    product = m.ForeignKey(Product, on_delete=m.PROTECT)
    name = m.CharField(max_length=140)
    spec = m.TextField()
    qty = m.PositiveIntegerField()
    needs = m.JSONField()
    options = m.JSONField(default=dict)
    estimate = m.PositiveIntegerField()
    made = m.PositiveIntegerField(default=0)
    pending = m.PositiveIntegerField(default=0)
    failed = m.PositiveIntegerField(default=0)
    passed = m.PositiveIntegerField(default=0)
    defect = m.TextField(blank=True)

    @property
    def remaining(self):
        return self.qty - self.made

    @property
    def proof(self):
        return max(self.proofs.all(), key=lambda p: p.revision, default=None)

    @property
    def shipped(self):
        return sum(s.qty for s in self.shipments.all())

    @property
    def delivered(self):
        return sum(s.qty for s in self.shipments.all() if s.received)

    @property
    def packable(self):
        return self.passed - self.shipped


class Quote(m.Model):
    cost = m.BigIntegerField(default=0)
    reviewed = m.BooleanField(default=True)
    proposed_by = m.ForeignKey(
        User, null=True, on_delete=m.PROTECT, related_name="proposals"
    )
    order = m.ForeignKey(Order, related_name="quotes", on_delete=m.CASCADE)
    revision = m.PositiveIntegerField()
    snapshot = m.JSONField()
    amount = m.BigIntegerField()
    deposit = m.BigIntegerField()
    expiry = m.DateField()
    created = m.DateTimeField(auto_now_add=True)
    accepted_at = m.DateTimeField(null=True)

    class Meta:
        unique_together = ("order", "revision")


class Proof(m.Model):
    pin_x = m.PositiveSmallIntegerField(null=True)
    pin_y = m.PositiveSmallIntegerField(null=True)
    line = m.ForeignKey(Line, related_name="proofs", on_delete=m.CASCADE)
    revision = m.PositiveIntegerField()
    image = m.ImageField(upload_to=private_path)
    spec = m.TextField()
    status = m.CharField(max_length=24, default="review")
    feedback = m.TextField(blank=True)
    decided_by = m.ForeignKey(User, null=True, on_delete=m.PROTECT)
    decided_at = m.DateTimeField(null=True)

    class Meta:
        unique_together = ("line", "revision")


class Payment(m.Model):
    order = m.ForeignKey(Order, related_name="payments", on_delete=m.PROTECT)
    reference = m.CharField(max_length=120)
    amount = m.BigIntegerField()
    created = m.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("order", "reference")


class Stock(m.Model):
    brand = m.ForeignKey(Brand, on_delete=m.PROTECT)
    sku = m.CharField(max_length=250)
    location = m.CharField(max_length=80, default="Main store")
    on_hand = m.PositiveIntegerField(default=0)
    reserved = m.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ("brand", "sku")

    @property
    def available(self):
        return self.on_hand - self.reserved


class Purchase(m.Model):
    cancelled_qty = m.PositiveIntegerField(default=0)
    order = m.ForeignKey(Order, related_name="purchases", on_delete=m.PROTECT)
    stock = m.ForeignKey(Stock, on_delete=m.PROTECT)
    supplier = m.CharField(max_length=120)
    eta = m.DateField()
    qty = m.PositiveIntegerField()
    received = m.PositiveIntegerField(default=0)
    cost = m.BigIntegerField()

    @property
    def outstanding(self):
        return self.qty - self.received - self.cancelled_qty


class Movement(m.Model):
    stock = m.ForeignKey(Stock, on_delete=m.PROTECT)
    order = m.ForeignKey(Order, null=True, on_delete=m.PROTECT)
    delta = m.IntegerField()
    allocated = m.IntegerField()
    reason = m.CharField(max_length=250)
    actor = m.ForeignKey(User, on_delete=m.PROTECT)
    created = m.DateTimeField(auto_now_add=True)


class Shipment(m.Model):
    line = m.ForeignKey(Line, related_name="shipments", on_delete=m.PROTECT)
    qty = m.PositiveIntegerField()
    tracking = m.CharField(max_length=160)
    received = m.BooleanField(default=False)
    evidence = m.CharField(max_length=160, blank=True)
    created = m.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("line", "tracking")


class Event(m.Model):
    order = m.ForeignKey(Order, related_name="events", null=True, on_delete=m.PROTECT)
    brand = m.ForeignKey(Brand, on_delete=m.PROTECT)
    actor = m.ForeignKey(User, on_delete=m.PROTECT)
    role = m.CharField(max_length=20)
    action = m.CharField(max_length=240)
    detail = m.TextField(blank=True)
    public = m.BooleanField(default=False)
    created = m.DateTimeField(auto_now_add=True)


class SizeRound(m.Model):
    id = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = m.ForeignKey(User, null=True, on_delete=m.CASCADE)
    browser = m.CharField(max_length=64, db_index=True)
    product = m.ForeignKey(Product, on_delete=m.CASCADE)
    target = m.PositiveIntegerField()
    expires = m.DateTimeField(db_index=True)
    closed = m.BooleanField(default=False)


class SizeVote(m.Model):
    campaign = m.ForeignKey(SizeRound, related_name="votes", on_delete=m.CASCADE)
    participant = m.CharField(max_length=64)
    size = m.CharField(max_length=160)

    class Meta:
        unique_together = ("campaign", "participant")


class WorkshopPhoto(m.Model):
    order = m.ForeignKey(Order, related_name="photos", on_delete=m.CASCADE)
    author = m.ForeignKey(User, on_delete=m.PROTECT)
    role = m.CharField(max_length=16)
    caption = m.CharField(max_length=240)
    image = m.ImageField(upload_to=private_path)
    shared = m.BooleanField(default=False)
    created = m.DateTimeField(auto_now_add=True)


class Referral(m.Model):
    code = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    buyer = m.OneToOneField(User, on_delete=m.CASCADE)


class Handoff(m.Model):
    """A single event may send different quantities to several teams."""

    event = m.ForeignKey(Event, on_delete=m.CASCADE, related_name="handoffs")
    team = m.CharField(max_length=16, choices=list(ROLES.items()), db_index=True)
    message = m.CharField(max_length=240)
    exception = m.BooleanField(default=False, db_default=False)
    read_by = m.ManyToManyField(User, related_name="+", blank=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["event", "team"], name="one_handoff_per_team")
        ]


PUSH_MODES = (
    ("sound", "All · sound"),
    ("quiet", "All · quiet"),
    ("issues", "Exceptions · sound"),
    ("issues_quiet", "Exceptions · quiet"),
    ("off", "Off"),
)


class PushPreference(m.Model):
    """A null user sets the seller's department default. No row means inherit."""

    user = m.ForeignKey(User, null=True, on_delete=m.CASCADE)
    brand = m.ForeignKey(Brand, on_delete=m.CASCADE)
    team = m.CharField(max_length=16, choices=list(ROLES.items()))
    mode = m.CharField(max_length=16, choices=PUSH_MODES)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["user", "brand", "team"], name="personal_push_rule"),
            m.UniqueConstraint(fields=["brand", "team"], condition=m.Q(user=None),
                               name="default_push_rule"),
        ]


class PushSubscription(m.Model):
    """One browser installation. Endpoint and encryption keys are private."""

    id = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = m.ForeignKey(User, on_delete=m.CASCADE)
    fingerprint = m.CharField(max_length=64, unique=True)
    endpoint = m.CharField(max_length=2048)
    p256dh = m.CharField(max_length=90)
    auth = m.CharField(max_length=24)
    created = m.DateTimeField(auto_now_add=True)


class PushDelivery(m.Model):
    subscription = m.ForeignKey(PushSubscription, on_delete=m.CASCADE)
    event = m.ForeignKey(Event, on_delete=m.CASCADE)
    due = m.DateTimeField(default=timezone.now, db_index=True)
    attempts = m.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["subscription", "event"], name="one_push_per_change")
        ]


class Notice(m.Model):
    event = m.OneToOneField(Event, on_delete=m.CASCADE)
    sent = m.BooleanField(default=False)
    attempts = m.PositiveIntegerField(default=0)
    created = m.DateTimeField(auto_now_add=True)


class Shift(m.Model):
    brand = m.ForeignKey(Brand, on_delete=m.PROTECT)
    user = m.ForeignKey(User, on_delete=m.PROTECT)
    started = m.DateTimeField(default=timezone.now)
    finished = m.DateTimeField(null=True)
    order = m.ForeignKey(Order, null=True, on_delete=m.PROTECT)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["brand", "user"],
                condition=m.Q(finished=None),
                name="one_open_shift_per_seller",
            )
        ]


class LeaveRequest(m.Model):
    brand = m.ForeignKey(Brand, on_delete=m.PROTECT)
    user = m.ForeignKey(User, on_delete=m.PROTECT)
    start = m.DateField()
    end = m.DateField()
    status = m.CharField(max_length=12, default="Pending")
    reviewer = m.ForeignKey(User, null=True, on_delete=m.PROTECT, related_name="+")
    decided = m.DateTimeField(null=True)


class Expense(m.Model):
    brand = m.ForeignKey(Brand, on_delete=m.PROTECT)
    recorded_by = m.ForeignKey(User, on_delete=m.PROTECT)
    date = m.DateField()
    reference = m.CharField(max_length=64)
    category = m.CharField(max_length=32)
    amount = m.PositiveBigIntegerField()

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["brand", "reference"], name="unique_seller_expense"
            )
        ]
