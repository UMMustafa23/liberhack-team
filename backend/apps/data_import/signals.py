"""Изтриване на файла от диска заедно с ImportBatch (и при каскадно изтриване на бизнеса)."""
from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.data_import.models import ImportBatch


@receiver(post_delete, sender=ImportBatch, dispatch_uid="data_import_delete_file")
def delete_import_file(sender, instance, **kwargs):
    if not instance.file:
        return
    storage, name = instance.file.storage, instance.file.name
    # Само след успешна транзакция: при rollback записът остава, значи и файлът.
    transaction.on_commit(lambda: storage.delete(name))
