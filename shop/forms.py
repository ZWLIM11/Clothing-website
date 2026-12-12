from django import forms
from .models import Product
from .workflow import clean_image, split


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
