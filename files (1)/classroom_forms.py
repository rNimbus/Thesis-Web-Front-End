# classroom/forms.py

from django import forms
from .models import Classroom


class ClassroomForm(forms.ModelForm):
    class Meta:
        model  = Classroom
        fields = ['name']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Grade 6 - Sampaguita'}),
        }


class JoinClassroomForm(forms.Form):
    code = forms.CharField(
        max_length=10,
        widget=forms.TextInput(attrs={'placeholder': 'RC-XXXX'}),
        label='Class Code',
    )

    def clean_code(self):
        return self.cleaned_data['code'].strip().upper()
