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


class PresentationImportForm(forms.Form):
    source_text = forms.CharField(required=False, strip=False, widget=forms.Textarea(attrs={"rows": 14, "spellcheck": "false"}), label="Texto estruturado")
    source_file = forms.FileField(required=False, widget=forms.ClearableFileInput(attrs={"accept": ".txt,.md"}), label="Arquivo .txt ou .md")

    def clean(self):
        from .importer import MAX_SOURCE_BYTES

        data = super().clean()
        source = data.get("source_text", "")
        upload = data.get("source_file")
        if bool(source.strip()) == bool(upload):
            raise forms.ValidationError("Cole o texto ou selecione um arquivo, apenas uma opção por vez.")
        if upload:
            if not upload.name.lower().endswith((".txt", ".md")):
                raise forms.ValidationError("Envie apenas arquivos .txt ou .md.")
            if upload.size > MAX_SOURCE_BYTES:
                raise forms.ValidationError("O arquivo excede 256 KiB.")
            try:
                source = upload.read().decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise forms.ValidationError("Salve o arquivo em UTF-8 antes de importar.") from exc
        if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise forms.ValidationError("O texto excede 256 KiB.")
        data["source"] = source
        return data
