from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import patch

from .serializers import AudioUploadSerializer
from .diarization_service import diarize_audio
from .alignment_service import align_speakers


class AudioUploadSerializerTests(TestCase):
    def test_accepts_mpeg_extension_with_generic_content_type(self):
        uploaded_file = SimpleUploadedFile(
            "ElevenLabs_2026-11-30T07_26_27__s50_sim75_v4.mp3.mpeg",
            b"audio data",
            content_type="application/octet-stream",
        )

        serializer = AudioUploadSerializer(data={"file": uploaded_file})

        self.assertTrue(serializer.is_valid(), serializer.errors)


class DiarizationServiceTests(TestCase):
    @patch("meetings.diarization_service.cache.get")
    def test_uses_diarization_from_current_transcription_for_each_speaker(self, cache_get):
        transcription_result = {
            "diarization": [
                {"start": 0.0, "end": 1.0, "text": "Hello", "speaker": "Speaker 1"},
                {"start": 1.0, "end": 2.0, "text": "Hi", "speaker": "Speaker 2"},
            ]
        }

        diarization = diarize_audio("/tmp/meeting.wav", transcription_result)
        aligned = align_speakers(transcription_result["diarization"], diarization)

        self.assertEqual(
            [segment["speaker"] for segment in aligned],
            ["Speaker 1", "Speaker 2"],
        )
        cache_get.assert_not_called()
