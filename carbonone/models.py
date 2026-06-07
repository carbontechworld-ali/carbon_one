from django.db import models

class File(models.Model):
    file = models.FileField(upload_to="uploads/")
    itemname = models.CharField(max_length=255, blank=True)
    scan = models.TextField(blank=True)
    classification = models.TextField(blank=True)
    def __str__(self):
        return self.file.name
    