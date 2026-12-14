"""Narrow Stripe boundary. No Stripe import or network call when billing is disabled."""
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def client_module():
    if not settings.MIVOTE_STRIPE_ENABLED:
        raise ImproperlyConfigured("Pagamentos não habilitados.")
    try:
        import stripe
    except ImportError as exc:
        raise ImproperlyConfigured("SDK Stripe não instalado no ambiente candidato.") from exc
    return stripe


def create_customer(tenant, *, idempotency_key):
    stripe = client_module()
    return stripe.Customer.create(
        name=tenant.name, metadata={"tenant_id": str(tenant.pk)},
        api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
        stripe_version=settings.MIVOTE_STRIPE_API_VERSION,
        idempotency_key=idempotency_key,
    )


def create_checkout(customer_id, price_id, tenant_id, success_url, cancel_url, *, idempotency_key):
    stripe = client_module()
    return stripe.checkout.Session.create(
        mode="subscription", customer=customer_id,
        line_items=[{"price": price_id, "quantity": 1}],
        payment_method_types=["card"],
        client_reference_id=str(tenant_id),
        success_url=success_url, cancel_url=cancel_url,
        subscription_data={"metadata": {"tenant_id": str(tenant_id)}},
        api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
        stripe_version=settings.MIVOTE_STRIPE_API_VERSION,
        idempotency_key=idempotency_key,
    )


def create_portal(customer_id, return_url):
    stripe = client_module()
    configuration = stripe.billing_portal.Configuration.retrieve(
        settings.MIVOTE_STRIPE_PORTAL_CONFIGURATION_ID,
        api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
        stripe_version=settings.MIVOTE_STRIPE_API_VERSION)
    features = configuration.get("features") if isinstance(configuration, dict) else configuration.features
    def value(obj, name):
        return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)
    cancellation = value(features, "subscription_cancel")
    update = value(features, "subscription_update")
    method = value(features, "payment_method_update")
    if (value(update, "enabled") or value(cancellation, "mode") != "at_period_end"
            or value(method, "enabled") is not True):
        raise ImproperlyConfigured("Portal Stripe não possui a política de assinatura aprovada.")
    return stripe.billing_portal.Session.create(
        customer=customer_id, return_url=return_url,
        configuration=settings.MIVOTE_STRIPE_PORTAL_CONFIGURATION_ID,
        api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
        stripe_version=settings.MIVOTE_STRIPE_API_VERSION,
    )


def verify_event(payload, signature):
    stripe = client_module()
    return stripe.Webhook.construct_event(payload, signature, settings.MIVOTE_STRIPE_WEBHOOK_SECRET)


def retrieve_subscription(external_id):
    stripe = client_module()
    return stripe.Subscription.retrieve(
        external_id, api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
        stripe_version=settings.MIVOTE_STRIPE_API_VERSION,
    )


def retrieve_price(external_id):
    stripe = client_module()
    return stripe.Price.retrieve(external_id, api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
                                 stripe_version=settings.MIVOTE_STRIPE_API_VERSION)


def retrieve_checkout(external_id):
    stripe = client_module()
    return stripe.checkout.Session.retrieve(external_id, api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
                                            stripe_version=settings.MIVOTE_STRIPE_API_VERSION)


def retrieve_invoice(external_id):
    stripe = client_module()
    return stripe.Invoice.retrieve(external_id, api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
                                   stripe_version=settings.MIVOTE_STRIPE_API_VERSION)


def retrieve_event(external_id):
    stripe = client_module()
    return stripe.Event.retrieve(
        external_id, api_key=settings.MIVOTE_STRIPE_SECRET_KEY,
        stripe_version=settings.MIVOTE_STRIPE_API_VERSION,
    )
