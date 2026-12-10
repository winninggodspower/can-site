from django.contrib import admin, messages
from unfold.admin import ModelAdmin
from .models import (
    Announcement,
    Event,
    Gallery,
    Giving,
    MeetingReport,
    NewsletterSubscriber,
    Publication,
    PublicationPayment,
    Welfare,
)
from .newsletter import sync_contact_to_resend
from ticketing.admin import SpeakerInline, TicketTypeInline

@admin.register(Announcement)
class AnnouncementAdmin(ModelAdmin):
    pass

@admin.register(Gallery)
class GalleryAdmin(ModelAdmin):
    pass

@admin.register(Giving)
class GivingAdmin(ModelAdmin):
    pass

@admin.register(MeetingReport)
class MeetingReportAdmin(ModelAdmin):
    pass

@admin.register(Welfare)
class WelfareAdmin(ModelAdmin):
    pass

@admin.register(Publication)
class PublicationAdmin(ModelAdmin):
    pass

@admin.register(PublicationPayment)
class PublicationPaymentAdmin(ModelAdmin):
    pass

@admin.register(Event)
class EventAdmin(ModelAdmin):
    list_display = ('title', 'event_date', 'city', 'is_featured', 'ticketing_enabled')
    list_filter = ('is_featured', 'ticketing_enabled', 'event_date')
    search_fields = ('title', 'theme', 'city')
    prepopulated_fields = {'slug': ('title',)}
    inlines = [TicketTypeInline, SpeakerInline]


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(ModelAdmin):
    list_display = ('email', 'is_active', 'synced_to_resend', 'welcome_email_sent', 'source', 'subscribed_at')
    list_filter = ('is_active', 'synced_to_resend', 'welcome_email_sent', 'source', 'subscribed_at')
    search_fields = ('email', 'resend_contact_id')
    readonly_fields = ('resend_contact_id', 'subscribed_at', 'updated_at')
    actions = ['resync_selected_to_resend']

    @admin.action(description='Re-sync selected subscribers to Resend')
    def resync_selected_to_resend(self, request, queryset):
        synced_count = 0
        failed_count = 0
        for subscriber in queryset:
            synced, contact_id, _ = sync_contact_to_resend(subscriber.email)
            if synced:
                subscriber.synced_to_resend = True
                if contact_id:
                    subscriber.resend_contact_id = contact_id
                subscriber.save(update_fields=['synced_to_resend', 'resend_contact_id', 'updated_at'])
                synced_count += 1
            else:
                failed_count += 1

        if synced_count:
            self.message_user(
                request,
                f'Successfully synced {synced_count} subscriber(s) to Resend.',
                level=messages.SUCCESS,
            )
        if failed_count:
            self.message_user(
                request,
                f'Failed to sync {failed_count} subscriber(s) to Resend. Check server logs for details.',
                level=messages.ERROR,
            )

