from django import forms

from .models import Choice, Presentation, Question


class PresentationForm(forms.ModelForm):
    class Meta:
        model = Presentation
        fields = ["title", "description"]
        widgets = {"title": forms.TextInput(attrs={"maxlength": 120}), "description": forms.Textarea(attrs={"rows": 3})}

    def clean_title(self):
        value = self.cleaned_data["title"].strip()
        if not value:
            raise forms.ValidationError("Informe um título.")
        return value


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ["text"]
        labels = {"text": "Enunciado"}

    def clean_text(self):
        value = self.cleaned_data["text"].strip()
        if not value:
            raise forms.ValidationError("Informe o enunciado.")
        return value


class ChoiceForm(forms.ModelForm):
    class Meta:
        model = Choice
        fields = ["text"]
        labels = {"text": "Alternativa"}

    def clean_text(self):
        value = self.cleaned_data["text"].strip()
        if not value:
            raise forms.ValidationError("Informe a alternativa.")
        return value
