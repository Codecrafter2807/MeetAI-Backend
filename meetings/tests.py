import os
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile

from .serializers import AudioUploadSerializer
from .diarization_service import diarize_audio
from .alignment_service import align_speakers
from .whisper_service import transcribe_audio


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


class TranscribeAudioTests(TestCase):
    @patch("meetings.whisper_service.DeepgramClient")
    def test_transcribes_file_like_audio_from_remote_storage(self, deepgram_client):
        response = SimpleNamespace(
            results=SimpleNamespace(
                channels=[
                    SimpleNamespace(
                        alternatives=[SimpleNamespace(transcript="Meeting transcript")]
                    )
                ],
                utterances=[],
            )
        )
        transcribe_file = (
            deepgram_client.return_value.listen.prerecorded.v.return_value.transcribe_file
        )
        transcribe_file.return_value = response

        with (
            patch.dict(os.environ, {"DEEPGRAM_API_KEY": "test-key"}),
            patch("meetings.whisper_service.PrerecordedOptions") as options_factory,
        ):
            result = transcribe_audio(BytesIO(b"audio bytes"))

        self.assertEqual(result["text"], "Meeting transcript")
        self.assertEqual(transcribe_file.call_args.args[0]["buffer"], b"audio bytes")
        options_factory.assert_called_once_with(
            model="nova-3",
            smart_format=True,
            utterances=True,
            diarize=True,
            language="multi",
            punctuate=True,
        )

    @patch("meetings.whisper_service.DeepgramClient")
    def test_preserves_speaker_changes_inside_one_utterance(self, deepgram_client):
        words = [
            SimpleNamespace(
                start=0.0, end=0.4, word="Hello", punctuated_word="Hello", speaker=0
            ),
            SimpleNamespace(
                start=0.5, end=1.0, word="Hi", punctuated_word="Hi.", speaker=1
            ),
        ]
        response = SimpleNamespace(
            results=SimpleNamespace(
                channels=[
                    SimpleNamespace(
                        alternatives=[
                            SimpleNamespace(
                                transcript="Hello Hi.",
                                words=words,
                            )
                        ]
                    )
                ],
                utterances=[
                    SimpleNamespace(
                        start=0.0,
                        end=1.0,
                        transcript="Hello Hi.",
                        speaker=0,
                    )
                ],
            )
        )
        transcribe_file = (
            deepgram_client.return_value.listen.prerecorded.v.return_value.transcribe_file
        )
        transcribe_file.return_value = response

        with patch.dict(os.environ, {"DEEPGRAM_API_KEY": "test-key"}):
            result = transcribe_audio(BytesIO(b"audio bytes"))

        aligned = align_speakers(result["segments"], result["diarization"])

        self.assertEqual(
            [segment["speaker"] for segment in aligned],
            ["Speaker 1", "Speaker 2"],
        )
