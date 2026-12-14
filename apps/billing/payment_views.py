"""Authenticated billing actions and signed Stripe webhook."""
from urllib.parse import urlsplit
import logging

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError, PermissionDenied
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.presentations.access import active_tenant
from apps.tenants.models import Membership
from . import stripe_gateway
from .models import BillingCustomer, StripePriceReference
from .payment_services import process_event, reserve_checkout, start_checkout

logger = logging.getLogger("mivote.operations")


def _billing_tenant(request):
    tenant = active_tenant(request, write=True)
    if not Membership.objects.filter(tenant=tenant, user=request.user, is_active=True,
                                     role__in=[Membership.Role.OWNER, Membership.Role.ADMIN]).exists():
        raise Http404
    if not EmailAddress.objects.filter(user=request.user, verified=True).exists():
        raise ValidationError("Confirme seu e-mail antes de contratar ou gerenciar pagamentos.")
    return tenant


@login_required
@require_POST
def checkout(request):
    if not settings.MIVOTE_STRIPE_ENABLED:
        raise Http404
    try:
        tenant = _billing_tenant(request)
        reference_id = int(request.POST.get("price_reference", ""))
        attempt = reserve_checkout(tenant.pk, request.user, reference_id)
        url = start_checkout(attempt)
    except (ValueError, TypeError, ValidationError, StripePriceReference.DoesNotExist) as exc:
        messages.error(request, exc.messages[0] if isinstance(exc, ValidationError) else "Selecione uma opção válida.")
        return redirect("my_plan")
    except (Http404, PermissionDenied):
        raise
    except Exception:
        logger.warning("billing_checkout_unavailable")
        messages.error(request, "Contratação temporariamente indisponível. Tente novamente mais tarde.")
        return redirect("my_plan")
    return redirect(url)


@login_required
@require_POST
def customer_portal(request):
    if not settings.MIVOTE_STRIPE_ENABLED:
        raise Http404
    try:
        tenant = _billing_tenant(request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("my_plan")
    try:
        customer = BillingCustomer.objects.get(tenant=tenant, environment=settings.MIVOTE_STRIPE_ENVIRONMENT)
    except BillingCustomer.DoesNotExist:
        raise Http404 from None
    try:
        remote = stripe_gateway.create_portal(customer.external_id,
            settings.MIVOTE_STRIPE_RETURN_ORIGIN.rstrip("/") + "/meu-plano/")
    except Exception:
        logger.warning("billing_portal_unavailable")
        messages.error(request, "Portal temporariamente indisponível.")
        return redirect("my_plan")
    url = remote.get("url") if isinstance(remote, dict) else remote.url
    parsed = urlsplit(url or "")
    if not (parsed.scheme == "https" and parsed.hostname == "billing.stripe.com"
            and not parsed.username and not parsed.password):
        return HttpResponseBadRequest("Portal indisponível.")
    return redirect(url)


@csrf_exempt
@require_POST
def stripe_webhook(request):
    if not settings.MIVOTE_STRIPE_ENABLED or len(request.body) > 256 * 1024:
        raise Http404
    signature = request.headers.get("Stripe-Signature", "")
    try:
        event = stripe_gateway.verify_event(request.body, signature)
    except Exception:
        return HttpResponseBadRequest("Assinatura inválida.")
    try:
        process_event(event)
    except ValidationError:
        logger.warning("billing_webhook_invalid_event")
        return HttpResponseBadRequest("Evento inválido.")
    except Exception:
        logger.warning("billing_webhook_reconcile_failed")
        return HttpResponse(status=503)
    return HttpResponse(status=200)
