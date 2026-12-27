from django.contrib import messages
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import profile_required
from core.staff import staff_required

from . import services
from .forms import DecisionForm, DocumentForm
from .models import DocumentType, VerificationDocument, VerificationRequest


@profile_required()
def my_verification(request):
    profile = request.profile
    req = services.current_request(profile)
    types = DocumentType.for_kind(profile.kind)
    editable = req.status in (VerificationRequest.Status.DRAFT, VerificationRequest.Status.NEEDS_MORE)
    qs = DocumentType.objects.filter(pk__in=[t.pk for t in types])
    form = DocumentForm(request.POST or None, request.FILES or None, doc_types=qs)
    if request.method == "POST" and editable and form.is_valid():
        doc = form.save(commit=False)
        doc.request = req
        doc.original_name = request.FILES["file"].name[:200]
        doc.save()
        messages.success(request, _("Document uploaded."))
        return redirect("verification:mine")
    have = {}
    for d in req.documents.select_related("doc_type"):
        have.setdefault(d.doc_type_id, []).append(d)
    checklist = [(t, have.get(t.pk, [])) for t in types]
    history = profile.verifications.exclude(pk=req.pk)[:5]
    return render(request, "verification/mine.html", {
        "req": req, "form": form, "checklist": checklist, "editable": editable,
        "missing": services.missing_required(req), "history": history})


@profile_required()
@require_POST
def delete_document(request, pk):
    doc = get_object_or_404(VerificationDocument, pk=pk, request__profile=request.profile)
    if doc.request.status not in (VerificationRequest.Status.DRAFT, VerificationRequest.Status.NEEDS_MORE):
        raise Http404
    doc.file.delete(save=False)
    doc.delete()
    messages.info(request, _("Document removed."))
    return redirect("verification:mine")


@profile_required()
@require_POST
def submit(request):
    req = services.current_request(request.profile)
    missing = services.missing_required(req)
    if missing:
        messages.error(request, _("Please upload: %(d)s") % {"d": ", ".join(m.name for m in missing)})
        return redirect("verification:mine")
    req.status = VerificationRequest.Status.SUBMITTED
    req.submitted_at = req.submitted_at or timezone.now()
    req.applicant_note = request.POST.get("note", "")[:1000]
    req.save()
    messages.success(request, _("Submitted. An officer will check your documents."))
    return redirect("verification:mine")


def document(request, pk):
    doc = get_object_or_404(VerificationDocument.objects.select_related("request__profile__user"), pk=pk)
    owner = request.user.is_authenticated and doc.request.profile.user_id == request.user.id
    if not owner and not request.user.has_perm("verification.view_identity_documents"):
        raise Http404
    return services.serve_private(request, doc.file, str(doc))


# ------------------------------------------------------------------ staff

@staff_required("verification.decide_verification")
def queue(request):
    status = request.GET.get("status", "submitted")
    kind = request.GET.get("kind", "")
    qs = VerificationRequest.objects.select_related("profile__user", "assigned_to").annotate(n=Count("documents"))
    if status:
        qs = qs.filter(status=status)
    if kind:
        qs = qs.filter(profile__kind=kind)
    if request.GET.get("mine"):
        qs = qs.filter(assigned_to=request.user)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(profile__display_name__icontains=q) | Q(profile__user__email__icontains=q) |
                       Q(profile__company_name__icontains=q))
    counts = dict(VerificationRequest.objects.values_list("status").annotate(c=Count("id")))
    return render(request, "verification/queue.html", {"items": qs[:200], "status": status, "kind": kind, "q": q,
                                                        "counts": counts, "statuses": VerificationRequest.Status.choices})


@staff_required("verification.decide_verification")
def review(request, pk):
    req = get_object_or_404(VerificationRequest.objects.select_related("profile__user"), pk=pk)
    form = DecisionForm(request.POST or None)
    if request.method == "POST" and "assign" in request.POST:
        req.assigned_to = request.user
        req.save(update_fields=["assigned_to"])
        return redirect("verification:review", pk=pk)
    if request.method == "POST" and form.is_valid():
        d, msg = form.cleaned_data["decision"], form.cleaned_data["message"]
        req.internal_note = form.cleaned_data["internal_note"]
        if d == "approve":
            services.approve(req, request.user, msg)
            messages.success(request, _("Approved."))
        elif d == "more":
            services.ask_more(req, request.user, msg)
            messages.success(request, _("Applicant asked for more documents."))
        else:
            amount = services.reject(req, request.user, msg)
            messages.success(request, _("Rejected. Refund: BDT %(a)s") % {"a": amount})
        return redirect("verification:queue")
    profile = req.profile
    others = profile.user.profiles.exclude(pk=profile.pk)
    same_nid = []
    if profile.user.nid_number:
        from accounts.models import User
        same_nid = User.objects.filter(nid_number=profile.user.nid_number).exclude(pk=profile.user_id)
    return render(request, "verification/review.html", {
        "req": req, "p": profile, "form": form, "docs": req.documents.select_related("doc_type"),
        "missing": services.missing_required(req), "others": others, "same_nid": same_nid,
        "payments": profile.payments.filter(status__in=["paid", "refunded", "part_refunded"])[:5]})
