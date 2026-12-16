
from pathlib import Path
import os
from dotenv import load_dotenv
import dj_database_url

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env file
load_dotenv(BASE_DIR / '.env')


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/4.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv('SECRET_KEY')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = True if os.getenv('DEBUG') == 'True' else False

ALLOWED_HOSTS = [
    'churcharisenetwork.com.ng', 
    'ushengineering.com', 
    'www.churcharisenetwork.com.ng', 
    'localhost', 
    '127.0.0.1', 
    'churcharisenetworkintl.com.ng',
    'www.churcharisenetworkintl.com.ng',
    'can-site.orzn.app',
    'can-site.apps.orizon.ng',
    'cansite-cb142c3e60e4.herokuapp.com',
    '.herokuapp.com',
    'can-site.up.railway.app',
]

CSRF_TRUSTED_ORIGINS = [
    "https://can-site.orzn.app",
    "https://churcharisenetwork.com.ng",
    "https://www.churcharisenetwork.com.ng",
    "https://churcharisenetworkintl.com.ng",
    "https://www.churcharisenetworkintl.com.ng",
    "https://cansite-cb142c3e60e4.herokuapp.com",
    "https://can-site.up.railway.app"
]


# Application definition

INSTALLED_APPS = [
    "unfold",
    "unfold.contrib.filters",
    "unfold.contrib.forms",
    "unfold.contrib.inlines",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cloudinary_storage",
    "cloudinary",

    "main",
    "user_authentication",
    "publication",
    "course",
    "ticketing",
    "django_browser_reload",
]

# remove django browser_reload from INSTALLED_APPS in production
if not DEBUG:
    INSTALLED_APPS.remove("django_browser_reload")

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_browser_reload.middleware.BrowserReloadMiddleware",
]

ROOT_URLCONF = "can_site.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [os.path.join(BASE_DIR, 'templates')],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "can_site.wsgi.application"


# Database
# https://docs.djangoproject.com/en/4.2/ref/settings/#databases

if not DEBUG and os.getenv("DATABASE_URL"):
    DATABASES = {
        "default": dj_database_url.config(
            default=os.getenv("DATABASE_URL"),
            conn_max_age=600,
            engine="django.db.backends.postgresql",
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# Password validation
# https://docs.djangoproject.com/en/4.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/4.2/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = "Africa/Lagos"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/4.2/howto/static-files/

STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/'
MEDIA_ROOT = os.environ.get('MEDIA_ROOT') or BASE_DIR / 'media'

# Default primary key field type
# https://docs.djangoproject.com/en/4.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# paystack settings
PAYSTACK_SECRET_KEY = os.environ.get('PAYSTACK_SECRET_KEY')
PAYSTACK_PUBLIC_KEY = os.environ.get('PAYSTACK_PUBLIC_KEY')


# Email Configuration (ZeptoMail HTTP API by default; switchable via EMAIL_BACKEND)
EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'can_site.email_backends.ZeptoMailEmailBackend')
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.zeptomail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True') == 'True'
EMAIL_USE_SSL = os.getenv('EMAIL_USE_SSL', 'False') == 'True'
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', 'emailapikey')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', 15))
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'Church Arise Network <tickets@churcharisenetwork.com.ng>')
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# ZeptoMail / Zoho CPaaS HTTP API Configuration
ZEPTOMAIL_API_KEY = os.getenv('ZEPTOMAIL_API_KEY', '') or EMAIL_HOST_PASSWORD
ZEPTOMAIL_BOUNCE_ADDRESS = os.getenv('ZEPTOMAIL_BOUNCE_ADDRESS', '')

# Resend Newsletter Configuration
RESEND_API_KEY = os.getenv('RESEND_API_KEY', '')
RESEND_NEWSLETTER_SEGMENT_ID = os.getenv('RESEND_NEWSLETTER_SEGMENT_ID', '')


SITE_NAME = 'churcharisenetwork.com.ng'

DEPLOY_SECRET = os.environ.get('DEPLOY_SECRET') 
PROJECT_PATH = os.environ.get('PROJECT_PATH') 
VENV_PATH = os.environ.get('VENV_PATH')

# Django Unfold configuration
UNFOLD = {
    "SITE_TITLE": "Church Arise Network Admin",
    "SITE_HEADER": "Church Arise Network",
    "SITE_SUBHEADER": "Management Dashboard",
    "SHOW_HISTORY": True,
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": True,
    },
}

CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.environ.get('CLOUDINARY_CLOUD_NAME', ''),
    'API_KEY': os.environ.get('CLOUDINARY_API_KEY', ''),
    'API_SECRET': os.environ.get('CLOUDINARY_API_SECRET', ''),
    'PREFIX': '',
}

STORAGES = {
    "default": {
        "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

