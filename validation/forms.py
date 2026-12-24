from django import forms

from .models import Contribution, Feedback, Reply


def rating_field(label, low, high):
    choices = (("", "Choose a rating"), (1, f"1 — {low}"), (2, "2"), (3, "3"), (4, "4"), (5, f"5 — {high}"))
    return forms.TypedChoiceField(label=label, choices=choices, coerce=int)


def yes_no_field(label, required=False, widget=None):
    choices = (("", "Skip this question"), ("yes", "Yes"), ("no", "No"))
    return forms.TypedChoiceField(
        label=label,
        required=required,
        coerce=lambda answer: answer == "yes",
        choices=choices[1:] if required else choices,
        empty_value=None,
        widget=widget,
    )


class TestContextForm(forms.Form):
    tried = yes_no_field("Did you try this product?", required=True, widget=forms.RadioSelect)
    test_context = forms.CharField(
        label="What did you try or look at?",
        max_length=300,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class FeedbackForm(forms.ModelForm):
    solves_problem = yes_no_field("Does it solve a real problem?")
    usefulness = rating_field("How useful is it to you?", "Not useful", "Very useful")
    regular_use = yes_no_field("Would you use it regularly?")
    recommend = yes_no_field("Would you recommend it?")
    clarity = rating_field("How easy is it to understand?", "Hard to understand", "Easy to understand")
    satisfaction = rating_field("How satisfied are you with what you saw?", "Very dissatisfied", "Very satisfied")
    completed_interest = yes_no_field("Would you use a completed version?")
    purchase_interest = yes_no_field("Would you consider buying it if offered for sale?")

    class Meta:
        model = Feedback
        fields = (
            "solves_problem", "usefulness", "regular_use", "recommend", "clarity", "satisfaction",
            "completed_interest", "purchase_interest", "body", "missing_features", "issues",
        )
        labels = {
            "body": "What worked and what would you improve?",
            "missing_features": "What features are missing?",
            "issues": "What problems did you experience?",
        }
        widgets = {
            "body": forms.Textarea(attrs={"rows": 4}),
            "missing_features": forms.Textarea(attrs={"rows": 3}),
            "issues": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        if not product.open_to_purchase:
            self.fields.pop("purchase_interest")
        if not self.is_bound:
            for field in ("solves_problem", "regular_use", "recommend", "completed_interest", "purchase_interest"):
                if isinstance(self.initial.get(field), bool):
                    self.initial[field] = "yes" if self.initial[field] else "no"


class ContributionForm(forms.ModelForm):
    rating = rating_field("How was your experience?", "Poor", "Excellent")

    class Meta:
        model = Contribution
        fields = ("kind", "title", "body", "rating")
        labels = {"kind": "Suggestion type", "body": "Details"}
        widgets = {"body": forms.Textarea(attrs={"rows": 6})}

    def __init__(self, *args, tab, **kwargs):
        super().__init__(*args, **kwargs)
        if tab == "suggestions":
            self.fields["kind"].choices = [
                (kind, kind.label) for kind in Contribution.SUGGESTION_KINDS
            ]
        else:
            self.fields.pop("kind")
        if tab != "reviews":
            self.fields.pop("rating")


class ReplyForm(forms.ModelForm):
    class Meta:
        model = Reply
        fields = ("body",)
        labels = {"body": "Your reply"}
        widgets = {"body": forms.Textarea(attrs={"rows": 3})}


class StatusForm(forms.ModelForm):
    class Meta:
        model = Contribution
        fields = ("status",)
        labels = {"status": "Suggestion status"}
