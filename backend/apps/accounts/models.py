from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """
    Собствен потребителски модел.

    Засега е празен — създава се от самото начало, за да могат полетата
    да се добавят по-късно (шаг 4) без проблеми с миграциите.
    """
