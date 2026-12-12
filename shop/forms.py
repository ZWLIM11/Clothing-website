from django import forms
from django.utils import timezone
from .models import Brand, Product
from .workflow import clean_image, split


class CampaignForm(forms.ModelForm):
    accent = forms.ChoiceField(required=False, choices=[
        ("", "Seller default"), ("copper", "Copper"), ("ice", "Ice blue"),
        ("sage", "Sage"), ("champagne", "Champagne"),
    ])

    class Meta:
        model = Brand
        fields = ("headline", "subheading", "introduction", "accent")

    def clean(self):
        fields = super().clean()
        if bool(fields.get("headline")) != bool(fields.get("subheading")):
            raise forms.ValidationError("Enter both headline lines or leave both blank.")
        return fields


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "category",
            "collections",
            "description",
            "colours",
            "finishes",
            "sizes",
            "components",
            "size_guide",
            "lead_time",
            "minimum",
            "price",
            "tiers",
            "active",
            "instant",
        ]

    picture = forms.ImageField(
        required=False, help_text="Optional PNG or JPEG up to 6 MB"
    )

    def clean_picture(self):
        f = self.cleaned_data.get("picture")
        try:
            return clean_image(f) if f else None
        except ValueError as exc:
            raise forms.ValidationError(str(exc)) from exc

    def clean(self):
        d = super().clean()
        if d.get("sizes") and d.get("components"):
            raise forms.ValidationError("Use sizes or kit components.")
        for k in ["sizes", "components", "colours", "finishes", "collections"]:
            parts = split(d.get(k, ""))
            if len(parts) != len(set(parts)) or any("/" in x for x in parts):
                raise forms.ValidationError("Use distinct options without slashes.")
            if k == "collections":
                d[k] = ", ".join(parts)
        if not d.get("price") or not d.get("minimum"):
            raise forms.ValidationError("Specify a positive price and minimum.")
        tiers = d.get("tiers") or {}
        if not isinstance(tiers, dict) or any(
            not k.isascii()
            or not k.isdigit()
            or len(k) > 6
            or k != str(int(k))
            or not 0 < int(k) <= 100000
            or type(v) != int
            or not 0 < v <= (d.get("price") or 0)
            for k, v in tiers.items()
        ):
            raise forms.ValidationError(
                "Use positive quantity thresholds and unit prices in sen no higher than the base price."
            )
        d["tiers"] = tiers
        if d.get("instant") and "Plain" not in split(d.get("finishes", "")):
            raise forms.ValidationError("Add Plain to finishes for direct orders.")
        return d


class ProjectBriefForm(forms.Form):
    item = forms.ChoiceField(label="What do you need?")
    quantity = forms.IntegerField(label="Estimated quantity", min_value=1, max_value=100000)
    finish = forms.ChoiceField(label="Branding method")
    deadline = forms.DateField(
        label="Requested delivery date",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    details = forms.CharField(
        label="Project notes",
        required=False,
        max_length=1400,
        widget=forms.Textarea(attrs={"rows": 5}),
    )

    def __init__(self, *args, items, finishes, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        self.fields["quantity"].widget.attrs.update(placeholder="e.g. 80", inputmode="numeric")
        self.fields["details"].widget.attrs.update(
            rows=3,
            placeholder="Colours, logo placement, sizes or delivery location" if "Embroidery" in finishes
            else "Budget per gift, packaging, message or delivery locations",
        )
        self.fields["item"].choices = [("", "Choose an item")] + [
            (item, item) for item in items
        ]
        self.fields["finish"].choices = [(x, x) for x in (*finishes, "Plain", "Discuss options")]
        self.fields["deadline"].widget.attrs["min"] = timezone.localdate().isoformat()

    def clean_deadline(self):
        deadline = self.cleaned_data.get("deadline")
        if deadline and deadline < timezone.localdate():
            raise forms.ValidationError("Choose today or a future date.")
        return deadline
