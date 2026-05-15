# classroom/views.py

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.views import View
from .models import Classroom, Enrollment
from assessment.models import Assessment, StudentAssignment
from accounts.forms import JoinClassroomForm   # reuse form from accounts


class DashboardView(LoginRequiredMixin, View):
    """
    Routes teacher → classroom dashboard
    Routes student → their active assessment (or a waiting room)
    """
    def get(self, request):
        user = request.user

        if user.is_teacher:
            classrooms = Classroom.objects.filter(teacher=user).prefetch_related(
                'enrollments__student', 'assessments'
            )
            # Pick the first classroom for the main view (teachers usually have one)
            classroom = classrooms.first()
            if not classroom:
                messages.info(request, 'Create your first classroom to get started.')
                return redirect('classroom:create')

            # Collect all student assignments for this classroom's assessments
            assignments = StudentAssignment.objects.filter(
                assessment__classroom=classroom
            ).select_related('student', 'assessment', 'result')

            return render(request, 'classroom/teacher_dashboard.html', {
                'classroom':   classroom,
                'assignments': assignments,
            })

        else:
            # Student: show all their assignments
            assignments = StudentAssignment.objects.filter(
                student=user
            ).select_related('assessment__classroom', 'result')

            return render(request, 'classroom/student_dashboard.html', {
                'assignments': assignments,
            })


class CreateClassroomView(LoginRequiredMixin, View):
    template_name = 'classroom/create.html'

    def get(self, request):
        if not request.user.is_teacher:
            return redirect('classroom:dashboard')
        from .forms import ClassroomForm
        return render(request, self.template_name, {'form': ClassroomForm()})

    def post(self, request):
        if not request.user.is_teacher:
            return redirect('classroom:dashboard')
        from .forms import ClassroomForm
        form = ClassroomForm(request.POST)
        if form.is_valid():
            classroom = form.save(commit=False)
            classroom.teacher = request.user
            classroom.save()
            messages.success(request, f'Classroom "{classroom.name}" created! Code: {classroom.code}')
            return redirect('classroom:dashboard')
        return render(request, self.template_name, {'form': form})


class JoinClassroomView(LoginRequiredMixin, View):
    """Student joins a classroom using the RC-XXXX code."""
    template_name = 'classroom/join.html'

    def get(self, request):
        return render(request, self.template_name, {'form': JoinClassroomForm()})

    def post(self, request):
        form = JoinClassroomForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data['code'].upper()
            classroom = Classroom.objects.filter(code=code).first()
            if not classroom:
                form.add_error('code', 'No classroom found with that code.')
                return render(request, self.template_name, {'form': form})

            enrollment, created = Enrollment.objects.get_or_create(
                student=request.user, classroom=classroom
            )
            if created:
                # Auto-assign any active assessments
                for assessment in classroom.assessments.filter(is_active=True):
                    StudentAssignment.objects.get_or_create(
                        student=request.user, assessment=assessment
                    )
                messages.success(request, f'Joined {classroom.name}!')
            else:
                messages.info(request, f'You are already in {classroom.name}.')

            return redirect('classroom:dashboard')

        return render(request, self.template_name, {'form': form})
