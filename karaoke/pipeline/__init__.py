"""Verarbeitungsschritte pro Song.

Die Modell-Schritte liegen hinter den schlanken Schnittstellen in
`interfaces.py`. Die echten Implementierungen (Demucs, mlx-whisper, mlx-lm)
importieren ihre schweren Pakete erst beim Aufruf, damit dieses Paket auch
ohne sie importierbar bleibt (Tests, andere Systeme).
"""
