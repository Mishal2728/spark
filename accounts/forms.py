from django import forms
from django.conf import settings
from django.contrib.auth.forms import PasswordChangeForm as DjangoPasswordChangeForm
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from . import firebase
from .models import Profile, Report

User = get_user_model()


class RegistrationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if settings.FIREBASE_CONFIG:
            self.fields["email"] = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email"}))
            self.order_fields(["email", "username", "password1", "password2"])

    def save(self, commit=True):
        if not settings.FIREBASE_CONFIG:
            return super().save(commit)
        user = self.instance
        user.email = self.cleaned_data["email"]
        return firebase.register(user, self.cleaned_data["password1"])

    def clean_username(self):
        username = self.cleaned_data["username"].lower()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is taken. Choose another or sign in.", code="unique")
        return username


class PublicOnboardingForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("interests",)
        widgets = {"interests": forms.CheckboxSelectMultiple}


class CreatorOnboardingForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("display_name", "bio")
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["display_name"].required = True


class UsernameForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("username",)

    def clean_username(self):
        username = self.cleaned_data["username"].lower()
        if User.objects.filter(username__iexact=username).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This username is already in use.")
        return username


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("display_name", "bio", "interests")
        widgets = {"bio": forms.Textarea(attrs={"rows": 4}), "interests": forms.CheckboxSelectMultiple}


class AppearanceForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("appearance",)
        widgets = {"appearance": forms.RadioSelect}


class ConfirmDeleteForm(forms.Form):
    password = forms.CharField(strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    confirm = forms.BooleanField(label="Delete my account and my contributions")

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        password = self.cleaned_data["password"]
        if hasattr(self.user, "firebase_identity"):
            try:
                self.firebase_token = firebase.reauthenticate(self.user, password)
            except firebase.FirebaseError as exc:
                raise forms.ValidationError(str(exc)) from exc
        elif not self.user.check_password(password):
            raise forms.ValidationError("Enter your current password.")
        return password

    def delete_remote(self):
        if hasattr(self, "firebase_token"):
            firebase.delete(self.user, self.firebase_token)


class ReportForm(forms.Form):
    reason = forms.ChoiceField(choices=Report.Reason.choices)
    detail = forms.CharField(
        required=False,
        max_length=1500,
        label="What should moderators know?",
        widget=forms.Textarea(attrs={"rows": 4}),
    )


class EmailSignInForm(forms.Form):
    email = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "username"}))
    password = forms.CharField(strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = None

    def clean(self):
        values = super().clean()
        if not self.errors:
            try:
                self.user = firebase.sign_in(values["email"], values["password"])
            except firebase.FirebaseError as exc:
                raise forms.ValidationError(str(exc)) from exc
        return values

    def get_user(self):
        return self.user


class PasswordChangeForm(DjangoPasswordChangeForm):
    def clean_old_password(self):
        if not hasattr(self.user, "firebase_identity"):
            return super().clean_old_password()
        password = self.cleaned_data["old_password"]
        try:
            self.firebase_token = firebase.reauthenticate(self.user, password)
        except firebase.FirebaseError as exc:
            raise forms.ValidationError(str(exc)) from exc
        return password

    def save(self, commit=True):
        if hasattr(self, "firebase_token"):
            return firebase.change_password(self.user, self.firebase_token, self.cleaned_data["new_password1"])
        return super().save(commit)
