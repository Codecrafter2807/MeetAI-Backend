import logging
import os
from typing import BinaryIO
from django.conf import settings
from deepgram import DeepgramClient, PrerecordedOptions, FileSource

from .transcript_cleanup import collapse_consecutive_duplicate_segments, segments_to_full_text

logger = logging.getLogger(__name__)


def _speaker_name(speaker_id):
    if speaker_id is None:
        return "Unknown"
    if isinstance(speaker_id, str) and speaker_id.startswith("Speaker "):
        return speaker_id
    try:
        return f"Speaker {int(speaker_id) + 1}"
    except (TypeError, ValueError):
        return f"Speaker {speaker_id}"


def _segments_from_words(words):
    if not any(getattr(word, "speaker", None) is not None for word in words):
        return []

    segments = []
    for word in words:
        speaker = _speaker_name(getattr(word, "speaker", None))
        text = (
            getattr(word, "punctuated_word", None)
            or getattr(word, "word", None)
            or ""
        ).strip()
        start = float(word.start)
        end = float(word.end)

        if not segments or segments[-1]["speaker"] != speaker:
            segments.append(
                {"start": start, "end": end, "text": text, "speaker": speaker}
            )
        else:
            segments[-1]["end"] = end
            if text:
                segments[-1]["text"] = " ".join(
                    part for part in (segments[-1]["text"], text) if part
                )

    return segments


def transcribe_audio(audio_source: str | BinaryIO):
    """
    Transcribe audio using Deepgram API (High speed, High accuracy, Multi-language).
    """
    try:
        api_key = os.environ.get("DEEPGRAM_API_KEY")
        if not api_key:
            logger.error("DEEPGRAM_API_KEY not found in environment.")
            return None

        deepgram = DeepgramClient(api_key)

        if hasattr(audio_source, "read"):
            buffer_data = audio_source.read()
            source_name = getattr(audio_source, "name", "audio stream")
        else:
            source_name = audio_source
            with open(audio_source, "rb") as file:
                buffer_data = file.read()

        payload: FileSource = {
            "buffer": buffer_data,
        }

        options = PrerecordedOptions(
            model="nova-2",
            smart_format=True,
            utterances=True,
            diarize=True,  # We get speaker info for free here
            language="hi", # Default to Hindi/English mixed (Nova-2 is great at this)
            punctuate=True,
        )

        logger.info("Sending audio to Deepgram for transcription: %s", source_name)
        response = deepgram.listen.prerecorded.v("1").transcribe_file(payload, options)

        # Parse Deepgram response to match the existing Whisper format
        # So that the rest of your code doesn't break!
        
        alternative = response.results.channels[0].alternatives[0]
        full_text = alternative.transcript
        
        # Word-level speaker labels retain speaker changes inside an utterance.
        segments = _segments_from_words(getattr(alternative, "words", None) or [])

        # Fall back to utterances when word-level speaker labels aren't available.
        utterances = response.results.utterances or []
        if not segments:
            segments = [
                {
                    "start": utt.start,
                    "end": utt.end,
                    "text": utt.transcript,
                    "speaker": _speaker_name(getattr(utt, "speaker", None)),
                }
                for utt in utterances
            ]

        speaker_count = len({segment["speaker"] for segment in segments})
        logger.info(
            "Deepgram transcription complete. Length: %s chars, %s speakers",
            len(full_text),
            speaker_count,
        )

        return {
            "text": full_text,
            "segments": segments,
            "diarization": segments, # We provide this for diarization_service to use
        }

    except Exception as e:
        logger.exception("Deepgram transcription error: %s", e)
        return None
