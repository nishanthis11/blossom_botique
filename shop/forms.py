from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.validators import RegexValidator

from .models import ContactEnquiry, Review, UserProfile

User = get_user_model()

phone_validator = RegexValidator(r"^[0-9+\-\s]{10,15}$", "Enter a valid phone number (10-15 digits).")
pincode_validator = RegexValidator(r"^\d{6}$", "Enter a 6-digit pincode.")


class BootstrapFormMixin:
    """Adds Bootstrap 5 classes to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            w = field.widget
            current = w.attrs.get("class", "")
            if isinstance(w, forms.CheckboxInput):
                cls = "form-check-input"
            elif isinstance(w, forms.RadioSelect):
                cls = "form-check-input"
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                cls = "form-select"
            elif isinstance(w, forms.HiddenInput):
                cls = ""
            else:
                cls = "form-control"
            w.attrs["class"] = f"{current} {cls}".strip()


# ------------------------------------------------------------------ auth
class EmailAuthForm(BootstrapFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Email address"
        self.fields["username"].widget.attrs.update({"autocomplete": "email", "autofocus": True})

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    email = forms.EmailField(label="Email address")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("first_name", "last_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["first_name"].label = "First name"
        self.fields["last_name"].label = "Last name"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if len(email) > 150:
            raise forms.ValidationError("Email address is too long.")
        if User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try signing in.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data["email"]
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class AccountForm(BootstrapFormMixin, forms.ModelForm):
    email = forms.EmailField(label="Email address")

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        clash = User.objects.filter(username__iexact=email).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("That email is already used by another account.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        if not user.is_staff:  # owners keep their own username
            user.username = user.email
        if commit:
            user.save()
        return user


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    phone = forms.CharField(required=False, validators=[phone_validator])
    pincode = forms.CharField(required=False, validators=[pincode_validator])

    class Meta:
        model = UserProfile
        fields = ("phone", "address", "city", "state", "pincode")
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}


# ------------------------------------------------------------------ checkout / contact / tracking
class CheckoutForm(BootstrapFormMixin, forms.Form):
    full_name = forms.CharField(max_length=120)
    email = forms.EmailField()
    phone = forms.CharField(max_length=20, validators=[phone_validator])
    address = forms.CharField(label="Address", widget=forms.Textarea(attrs={"rows": 3}))
    city = forms.CharField(max_length=80)
    state = forms.CharField(max_length=80)
    pincode = forms.CharField(max_length=6, validators=[pincode_validator])
    payment_method = forms.ChoiceField(
        choices=[("cod", "Cash on delivery"), ("upi", "UPI / bank transfer (details sent after you order)")],
        widget=forms.RadioSelect,
        initial="cod",
    )
    notes = forms.CharField(label="Order notes (optional)", required=False, widget=forms.Textarea(attrs={"rows": 2}))


class ContactForm(BootstrapFormMixin, forms.ModelForm):
    # Honeypot: real visitors never see or fill this.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))
    phone = forms.CharField(required=False, validators=[phone_validator])

    class Meta:
        model = ContactEnquiry
        fields = ("name", "email", "phone", "subject", "message")
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError("Spam detected.")
        return ""


class TrackForm(BootstrapFormMixin, forms.Form):
    order_number = forms.CharField(max_length=24, label="Order number")
    email = forms.EmailField(label="Email used at checkout")


class ReviewForm(BootstrapFormMixin, forms.ModelForm):
    rating = forms.TypedChoiceField(
        choices=[(5, "5 - Loved it"), (4, "4 - Very good"), (3, "3 - It's okay"), (2, "2 - Not great"), (1, "1 - Disappointed")],
        coerce=int,
    )

    class Meta:
        model = Review
        fields = ("rating", "title", "comment")
        widgets = {"comment": forms.Textarea(attrs={"rows": 4})}


class NewsletterForm(forms.Form):
    email = forms.EmailField()
