from django.contrib import admin

from .models import Project, Task, TaskAttachment


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "created_at")
    search_fields = ("name", "owner__username")


class TaskAttachmentInline(admin.TabularInline):
    model = TaskAttachment
    extra = 0
    raw_id_fields = ("document",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "status", "due_date")
    list_filter = ("status",)
    search_fields = ("title",)
    inlines = [TaskAttachmentInline]
