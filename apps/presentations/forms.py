from django import forms

from .models import Choice, Presentation, Question


class PresentationForm(forms.ModelForm):
    kind = forms.ChoiceField(choices=Presentation.Kind.choices, required=False)
    class Meta:
        model = Presentation
        fields = ["title", "description", "kind"]
        widgets = {"title": forms.TextInput(attrs={"maxlength": 120}), "description": forms.Textarea(attrs={"rows": 3})}

    def clean_title(self):
        value = self.cleaned_data["title"].strip()
        if not value:
            raise forms.ValidationError("Informe um título.")
        return value

    def clean_kind(self):
        return self.cleaned_data.get("kind") or (self.instance.kind if self.instance.pk else Presentation.Kind.OPINION)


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
