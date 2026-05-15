# results/views.py

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views import View
from results.models import AssessmentResult


class ResultDetailView(LoginRequiredMixin, View):
    """
    Shows score breakdown for one AssessmentResult.
    Accessible by the student who took it OR the classroom's teacher.
    URL: /results/<pk>/
    """
    template_name = 'results/detail.html'

    def get(self, request, pk):
        result = get_object_or_404(
            AssessmentResult.objects.select_related(
                'assignment__student',
                'assignment__assessment__classroom__teacher',
            ).prefetch_related('responses__question'),
            pk=pk,
        )

        # Permission: must be the student or the classroom teacher
        student = result.assignment.student
        teacher = result.assignment.assessment.classroom.teacher
        if request.user != student and request.user != teacher:
            return redirect('classroom:dashboard')

        # Build per-level data for the template
        bloom_levels = [
            {'key': 'remember',   'label': 'Remember',   'color': '#4a9eff', 'score': result.score_remember},
            {'key': 'understand', 'label': 'Understand', 'color': '#2ecc8a', 'score': result.score_understand},
            {'key': 'apply',      'label': 'Apply',      'color': '#e8a030', 'score': result.score_apply},
            {'key': 'analyze',    'label': 'Analyze',    'color': '#a060e8', 'score': result.score_analyze},
            {'key': 'evaluate',   'label': 'Evaluate',   'color': '#e85a7a', 'score': result.score_evaluate},
            {'key': 'create',     'label': 'Create',     'color': '#e85a1a', 'score': result.score_create},
        ]
        # Drop levels with no data
        bloom_levels = [b for b in bloom_levels if b['score'] is not None]

        phil_iri_desc = {
            'independent':   'Reads without difficulty',
            'instructional': 'Needs guided instruction',
            'frustration':   'Struggles significantly',
        }.get(result.phil_iri_level, '')

        return render(request, self.template_name, {
            'result':        result,
            'bloom_levels':  bloom_levels,
            'phil_iri_desc': phil_iri_desc,
            'is_teacher':    request.user == teacher,
            'nli_display':   f'Entailment — {result.nli_entailment}/{result.nli_total}',
        })


class ClassroomResultsView(LoginRequiredMixin, View):
    """
    Teacher-only: list all results for a classroom.
    URL: /results/classroom/<classroom_pk>/
    """
    template_name = 'results/classroom_results.html'

    def get(self, request, classroom_pk):
        if not request.user.is_teacher:
            return redirect('classroom:dashboard')

        from classroom.models import Classroom
        classroom = get_object_or_404(Classroom, pk=classroom_pk, teacher=request.user)

        results = AssessmentResult.objects.filter(
            assignment__assessment__classroom=classroom
        ).select_related('assignment__student', 'assignment__assessment').order_by('-completed_at')

        return render(request, self.template_name, {
            'classroom': classroom,
            'results':   results,
        })
