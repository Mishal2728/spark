from django import forms

from products.models import Product
from .models import Problem, Proposal


class ProblemForm(forms.ModelForm):
    description = forms.CharField(label="What happens today?", max_length=4000, widget=forms.Textarea(attrs={"rows": 5}))
    why = forms.CharField(label="Why does it need a solution?", required=False, max_length=1600, widget=forms.Textarea(attrs={"rows": 3}))
    affected_people = forms.CharField(label="Who experiences it?", required=False, max_length=1600, widget=forms.Textarea(attrs={"rows": 3}))
    limitations = forms.CharField(label="What have you tried?", required=False, max_length=1600, widget=forms.Textarea(attrs={"rows": 3}))
    expected_features = forms.CharField(label="What should a solution do?", required=False, max_length=1600, widget=forms.Textarea(attrs={"rows": 3}))
    desired_outcome = forms.CharField(label="What would a better outcome look like?", required=False, max_length=1600, widget=forms.Textarea(attrs={"rows": 3}))

    class Meta:
        model = Problem
        fields = ("title", "description", "why", "affected_people", "limitations", "expected_features", "desired_outcome")
        labels = {"title": "Give the problem a short title"}


class ProposalForm(forms.ModelForm):
    body = forms.CharField(label="Describe your solution or update", max_length=4000, widget=forms.Textarea(attrs={"rows": 5}))

    class Meta:
        model = Proposal
        fields = ("kind", "title", "body", "product")
        labels = {"kind": "What are you sharing?", "product": "Link one of your published products"}

    def __init__(self, *args, author, can_publish, **kwargs):
        super().__init__(*args, **kwargs)
        if can_publish:
            self.fields["product"].queryset = Product.objects.public().filter(creator=author)
        else:
            self.fields["kind"].choices = [(Proposal.Kind.SOLUTION, Proposal.Kind.SOLUTION.label)]
            self.fields.pop("product")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("kind") == Proposal.Kind.INVITATION and not cleaned.get("product"):
            self.add_error("product", "Choose the published product you want people to test.")
        return cleaned


class CommentForm(forms.Form):
    body = forms.CharField(label="Join the discussion", max_length=2500, widget=forms.Textarea(attrs={"rows": 4}))


class MessageForm(forms.Form):
    body = forms.CharField(label="Message", max_length=4000, widget=forms.Textarea(attrs={"rows": 5}))
