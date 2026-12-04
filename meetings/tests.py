from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile

from .serializers import AudioUploadSerializer


class AudioUploadSerializerTests(TestCase):
    def test_accepts_mpeg_extension_with_generic_content_type(self):
        uploaded_file = SimpleUploadedFile(
            "ElevenLabs_2026-11-30T07_26_27__s50_sim75_v4.mp3.mpeg",
            b"audio data",
            content_type="application/octet-stream",
        )

        serializer = AudioUploadSerializer(data={"file": uploaded_file})

        self.assertTrue(serializer.is_valid(), serializer.errors)
