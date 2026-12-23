import argostranslate.package
import argostranslate.translate


LANGUAGES = {
    "English": "en",
    "Spanish": "es",
    "French": "fr",
    "German": "de",
    "Hindi": "hi",
    "Japanese": "ja",
    "Korean": "ko",
    "Chinese (Simplified)": "zh",
    "Arabic": "ar",
    "Italian": "it",
    "Portuguese": "pt",
    "Russian": "ru"
}


def install_language(source, target):

    installed = argostranslate.package.get_installed_packages()

    for package in installed:
        if (
            package.from_code == source
            and package.to_code == target
        ):
            return

    argostranslate.package.update_package_index()

    available = argostranslate.package.get_available_packages()

    for package in available:
        if (
            package.from_code == source
            and package.to_code == target
        ):
            argostranslate.package.install_from_path(
                package.download()
            )
            return

    raise ValueError(
        f"Translation model unavailable: {source} to {target}"
    )


def translate_segments(segments, target_language, source_language):

    if source_language != target_language:

        if source_language != "en":
            install_language(source_language, "en")

        if target_language != "en":
            install_language("en", target_language)

    translated_segments = []

    for segment in segments:

        text = segment["text"]

        if source_language == target_language:
            translated_text = text

        else:
            translated_text = argostranslate.translate.translate(
                text,
                source_language,
                target_language
            )

        translated_segments.append({
            **segment,
            "translated_text": translated_text
        })

    return translated_segments