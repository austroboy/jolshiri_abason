from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils.translation import gettext_lazy as _

from .storage import ALLOWED_DOC_EXT, MAX_DOC_MB

doc_extension = FileExtensionValidator(ALLOWED_DOC_EXT)


def doc_size(f):
    if f.size > MAX_DOC_MB * 1024 * 1024:
        raise ValidationError(_("File is larger than %(n)s MB.") % {"n": MAX_DOC_MB})


def image_size(f):
    if f.size > 15 * 1024 * 1024:
        raise ValidationError(_("Photo is larger than 15 MB."))
