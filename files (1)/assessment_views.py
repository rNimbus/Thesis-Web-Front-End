# assessment/views.py

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.utils import timezone
from django.views import View
from .models import Assessment, Question, StudentAssignment, BloomsLevel
from .forms import AssessmentForm, QuestionFormSet, AnswerForm
from classroom.models import Classroom, Enrollment


# ─────────────────────────────────────
# TEACHER — Create / manage assessments
# ─────────────────────────────────────

class CreateAssessmentView(LoginRequiredMixin, View):
    template_name = 'assessment/create.html'

    def _get_classroom(self, request):
        return get_object_or_404(Classroom, teacher=request.user)

    def get(self, request):
        if not request.user.is_teacher:
            return redirect('classroom:dashboard')
        return render(request, self.template_name, {
            'form':     AssessmentForm(),
            'formset':  QuestionFormSet(),
        })

    def post(self, request):
        if not request.user.is_teacher:
            return redirect('classroom:dashboard')

        form    = AssessmentForm(request.POST)
        formset = QuestionFormSet(request.POST)

        if form.is_valid() and formset.is_valid():
            classroom  = self._get_classroom(request)
            assessment = form.save(commit=False)
            assessment.classroom  = classroom
            assessment.created_by = request.user
            assessment.save()

            formset.instance = assessment
            formset.save()

            # Auto-assign to every enrolled student
            for enrollment in classroom.enrollments.select_related('student'):
                StudentAssignment.objects.get_or_create(
                    student=enrollment.student,
                    assessment=assessment,
                )

            messages.success(request, f'Assessment "{assessment.title}" created and assigned!')
            return redirect('classroom:dashboard')

        return render(request, self.template_name, {
            'form':    form,
            'formset': formset,
        })


class AssessmentDetailView(LoginRequiredMixin, View):
    """Teacher view — shows all student submissions for one assessment."""
    template_name = 'assessment/detail.html'

    def get(self, request, pk):
        if not request.user.is_teacher:
            return redirect('classroom:dashboard')
        assessment  = get_object_or_404(Assessment, pk=pk, classroom__teacher=request.user)
        assignments = assessment.assignments.select_related('student', 'result')
        return render(request, self.template_name, {
            'assessment':  assessment,
            'assignments': assignments,
        })


# ─────────────────────────────────────
# STUDENT — Take an assessment
# ─────────────────────────────────────

class ReadingPassageView(LoginRequiredMixin, View):
    """
    Step 1 — student reads the passage before answering questions.
    URL: /assessment/<assignment_pk>/read/
    """
    template_name = 'assessment/reading.html'

    def get(self, request, pk):
        assignment = get_object_or_404(
            StudentAssignment, pk=pk, student=request.user
        )
        if assignment.status == StudentAssignment.STATUS_DONE:
            return redirect('results:detail', pk=assignment.result.pk)

        # Mark as started
        if assignment.status == StudentAssignment.STATUS_PENDING:
            assignment.status  = StudentAssignment.STATUS_STARTED
            assignment.started = timezone.now()
            assignment.save(update_fields=['status', 'started'])

        return render(request, self.template_name, {'assignment': assignment})


class TakeAssessmentView(LoginRequiredMixin, View):
    """
    Step 2 — student answers questions one by one (or all at once on submit).
    URL: /assessment/<assignment_pk>/take/
    Answers are POSTed as answer_<question_pk> fields.
    """
    template_name = 'assessment/take.html'

    def _get_assignment(self, request, pk):
        return get_object_or_404(
            StudentAssignment.objects.select_related('assessment'),
            pk=pk, student=request.user
        )

    def get(self, request, pk):
        assignment = self._get_assignment(request, pk)
        if assignment.status == StudentAssignment.STATUS_DONE:
            return redirect('results:detail', pk=assignment.result.pk)

        questions = assignment.assessment.questions.all()
        # Build one AnswerForm per question, pre-populated from session if available
        session_key = f'answers_{pk}'
        saved = request.session.get(session_key, {})

        forms = [
            {
                'question': q,
                'form':     AnswerForm(initial={'answer': saved.get(str(q.pk), '')}),
            }
            for q in questions
        ]
        return render(request, self.template_name, {
            'assignment': assignment,
            'forms':      forms,
        })

    def post(self, request, pk):
        assignment = self._get_assignment(request, pk)
        if assignment.status == StudentAssignment.STATUS_DONE:
            return redirect('results:detail', pk=assignment.result.pk)

        questions   = assignment.assessment.questions.all()
        session_key = f'answers_{pk}'

        # Collect answers from POST
        answers = {}
        for q in questions:
            key           = f'answer_{q.pk}'
            answers[str(q.pk)] = request.POST.get(key, '').strip()

        # Save to session so user can navigate back
        request.session[session_key] = answers

        # Check for empty answers
        unanswered = [q for q in questions if not answers.get(str(q.pk))]
        if unanswered:
            messages.warning(
                request,
                f'{len(unanswered)} question(s) still unanswered. Please complete all before submitting.'
            )
            forms = [
                {
                    'question': q,
                    'form':     AnswerForm(initial={'answer': answers.get(str(q.pk), '')}),
                }
                for q in questions
            ]
            return render(request, self.template_name, {
                'assignment': assignment,
                'forms':      forms,
            })

        # Hand off to scoring pipeline
        from results.scoring import score_submission
        result = score_submission(assignment, questions, answers)

        # Clean up session
        request.session.pop(session_key, None)

        return redirect('results:detail', pk=result.pk)
