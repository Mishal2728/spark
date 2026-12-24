from django import forms

from .models import Product, ProductMedia, ProductUpdate

MAX_IMAGE_BYTES = 6 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000
MAX_SCREENSHOTS = 8
IMAGE_TYPES = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "WEBP": ("image/webp", "webp")}


def check_image(upload):
    if upload.size > MAX_IMAGE_BYTES:
        raise forms.ValidationError("Each image must be 6 MB or smaller.")
    image = upload.image
    if image.format not in IMAGE_TYPES:
        raise forms.ValidationError("Upload a PNG, JPEG or WebP image.")
    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise forms.ValidationError("Use an image under 16 megapixels.")
    content_type, extension = IMAGE_TYPES[image.format]
    upload.content_type = content_type
    upload.name = f"image.{extension}"
    return upload


class ProductImageField(forms.ImageField):
    def clean(self, data, initial=None):
        if data and getattr(data, "size", 0) > MAX_IMAGE_BYTES:
            raise forms.ValidationError("Each image must be 6 MB or smaller.")
        upload = super().clean(data, initial)
        return check_image(upload) if upload else upload


class MultiImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultiImageField(ProductImageField):
    widget = MultiImageInput

    def clean(self, data, initial=None):
        clean = super().clean
        if isinstance(data, (list, tuple)):
            if len(data) > MAX_SCREENSHOTS:
                raise forms.ValidationError("Upload up to eight screenshots.")
            return [clean(image, initial) for image in data]
        return [clean(data, initial)] if data else []


class ProductForm(forms.ModelForm):
    media_help = "PNG, JPEG or WebP up to 6 MB each."
    logo = ProductImageField(required=False, help_text=media_help)
    cover = ProductImageField(required=False, help_text=media_help)
    screenshots = MultiImageField(required=False, help_text=f"{media_help} Up to eight total.")

    class Meta:
        model = Product
        fields = [
            "name", "summary", "category", "status", "description", "problem", "solution",
            "audience", "features", "tags", "availability", "website", "access_url", "demo_url",
            "feedback_request", "seeking_feedback", "seeking_testers", "open_source",
            "seeking_collaborators", "open_to_partnership", "open_to_purchase",
            "open_to_license", "open_to_asset_sale",
        ]
        labels = {
            "seeking_feedback": "I want feedback",
            "seeking_testers": "I need testers",
            "seeking_collaborators": "I want to work with others",
            "open_to_purchase": "People can ask to buy my product",
            "open_to_license": "People can ask to license my product",
        }
        widgets = {
            name: forms.Textarea(attrs={"rows": rows})
            for name, rows in {
                "description": 5, "problem": 3, "solution": 3, "features": 4, "feedback_request": 3,
            }.items()
        }

    def __init__(self, *args, publishing=False, **kwargs):
        super().__init__(*args, **kwargs)
        if publishing or self.instance.state == Product.State.PUBLISHED:
            for field in ("summary", "category", "description"):
                self.fields[field].required = True
        for name in ("logo", "cover", "screenshots"):
            self.fields[name].widget.attrs["accept"] = "image/png,image/jpeg,image/webp"

    def clean_screenshots(self):
        screenshots = self.cleaned_data["screenshots"]
        if self.instance.pk and screenshots:
            existing = self.instance.media.filter(kind=ProductMedia.Kind.SCREENSHOT).count()
            if existing + len(screenshots) > MAX_SCREENSHOTS:
                raise forms.ValidationError("Remove a screenshot before adding more than eight.")
        return screenshots


class ProductUpdateForm(forms.ModelForm):
    class Meta:
        model = ProductUpdate
        fields = ["title", "body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 6})}
