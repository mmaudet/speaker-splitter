"""
Script to separate audio by speaker using timestamp information from JSON.
Requires input WAV file and JSON file containing speaker segments.
Creates individual WAV files for each speaker with silence during other speakers' segments.

Michel-Marie MAUDET (michel.maudet@protonmail.com)
"""

import json
from pydub import AudioSegment
from pathlib import Path
import datetime
import sys
import argparse
import subprocess

# Check Python version
if sys.version_info < (3, 11):
    raise RuntimeError("This script requires Python 3.11 or higher")

def parse_timestamp_range(timestamp_range):
    """
    Parse a timestamp range in format "HH:MM-HH:MM" or "HH:MM:SS-HH:MM:SS"
    
    Args:
        timestamp_range: String in format "HH:MM-HH:MM" or "HH:MM:SS-HH:MM:SS"
    Returns:
        tuple: (start_time_ms, end_time_ms)
    """
    start_time, end_time = timestamp_range.split('-')
    
    # Add seconds if not present
    if len(start_time.split(':')) == 2:
        start_time += ':00'
    if len(end_time.split(':')) == 2:
        end_time += ':00'
        
    start_ms = timestamp_to_milliseconds(start_time)
    end_ms = timestamp_to_milliseconds(end_time)
    return start_ms, end_ms

def timestamp_to_milliseconds(time_str):
    """
    Convert time string in format "HH:MM:SS" to milliseconds.
    
    Args:
        time_str: String in format "HH:MM:SS"
    Returns:
        int: Time in milliseconds
    """
    # If the format has a comma or dot for milliseconds, standardize it
    if ',' in time_str:
        time_str = time_str.replace(',', '.')
        
    # Parse time
    try:
        time_parts = time_str.split(':')
        hours = int(time_parts[0])
        minutes = int(time_parts[1])
        seconds = float(time_parts[2])
        
        total_milliseconds = int((hours * 3600 + minutes * 60 + seconds) * 1000)
        return total_milliseconds
    except Exception as e:
        sys.exit(f"Error parsing time string '{time_str}': {str(e)}")
        return 0

def convert_mp3_to_wav(mp3_path):
    """Convert MP3 file to WAV format."""
    wav_path = str(Path(mp3_path).with_suffix('.wav'))
    print(f"Converting {mp3_path} to WAV format...")
    subprocess.run(['ffmpeg', '-i', mp3_path, '-acodec', 'pcm_s16le', '-ar', '44100', wav_path], 
                  check=True, capture_output=True)
    return wav_path

def create_speaker_audio(input_audio_path, segments_data, speaker_id, output_path):
    """
    Create an audio file for a specific speaker with silence when others are speaking.
    
    Args:
        input_audio_path (str): Path to the input audio file
        segments_data (dict): JSON data containing speech segments
        speaker_id (str): ID of the speaker to extract
        output_path (str): Path for the output file
    """
    # Load the complete audio
    # Get file extension
    file_extension = Path(input_audio_path).suffix.lower()
    print(f"Loading audio file: {input_audio_path}")
    
    try:
        # Convert MP3 to WAV if necessary
        if file_extension == '.mp3':
            wav_path = convert_mp3_to_wav(input_audio_path)
            audio = AudioSegment.from_wav(wav_path)
            # Clean up temporary WAV file after loading
            Path(wav_path).unlink()
        elif file_extension == '.wav':
            audio = AudioSegment.from_wav(input_audio_path)
        else:
            raise ValueError(f"Unsupported audio format: {file_extension}. Please use MP3 or WAV files.")
    except FileNotFoundError:
        sys.exit(f"Error: Audio file '{input_audio_path}' not found")
    except Exception as e:
        sys.exit(f"Error loading audio file: {str(e)}")
    
    total_duration = len(audio)
    
    # Create silent audio of the same duration
    silent_audio = AudioSegment.silent(duration=total_duration)

    # For each segment of the speaker, copy the corresponding audio
    print(f"Processing segments for {speaker_id}...")
    # Handle both list and dictionary formats
    segments = segments_data if isinstance(segments_data, list) else segments_data.get('segments', [])
    for segment in segments:
        if segment['speaker'] == speaker_id:
            # Handle different timestamp formats
            if 'timestamp' in segment:
                start_ms, end_ms = parse_timestamp_range(segment['timestamp'])
            elif 'start' in segment and 'end' in segment:
                start_ms = timestamp_to_milliseconds(segment['start'])
                end_ms = timestamp_to_milliseconds(segment['end'])
            else:
                print(f"Warning: Skipping segment without proper timestamp information: {segment}")
                continue
            
            # Extract the audio segment and place it at the correct position
            segment_audio = audio[start_ms:end_ms]
            silent_audio = silent_audio.overlay(segment_audio, position=start_ms)
            #tmp_voice = tmp_voice.append(segment_audio, crossfade=0)
            
    # Save the result
    print(f"Exporting audio file for {speaker_id}")
    silent_audio.export(output_path, format="wav")

def process_audio(input_audio_path, json_path):
    """
    Main function that processes the audio and creates files for each speaker.
    
    Args:
        input_audio_path (str): Path to the input audio file
        json_path (str): Path to the JSON file containing segments
    """
    print("Starting audio separation process...")
    
    # Check if input files exist
    if not Path(input_audio_path).exists():
        sys.exit(f"Error: Input audio file '{input_audio_path}' not found")
    if not Path(json_path).exists():
        sys.exit(f"Error: JSON file '{json_path}' not found")
    
    # Load JSON data
    print(f"Loading JSON data from: {json_path}")
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            segments_data = json.load(f)
    except json.JSONDecodeError:
        sys.exit(f"Error: Invalid JSON format in '{json_path}'")
    except Exception as e:
        sys.exit(f"Error reading JSON file: {str(e)}")
    
    # Identify unique speakers
    # Check if segments_data is a list or a dictionary with a 'segments' key
    if isinstance(segments_data, list):
        segments = segments_data
    else:
        segments = segments_data.get('segments', [])
    speakers = set(segment['speaker'] for segment in segments)
    if not speakers:
        sys.exit("Error: No speaker segments found in JSON file")
    
    print(f"Found {len(speakers)} unique speakers: {', '.join(speakers)}")
    
    # Process each speaker
    for speaker in speakers:
        #output_path = output_dir / f"output-audio-{speaker.lower()}.wav"
        output_path = f"output-audio-{speaker}.wav"
        print(f"\nProcessing speaker: {speaker}")
        create_speaker_audio(input_audio_path, segments_data, speaker, str(output_path))
        print(f"Successfully created: {output_path}")

def main():
    """Parse command line arguments and run the audio processing."""
    # Create argument parser
    parser = argparse.ArgumentParser(
        description='Separate audio by speaker using diarization data.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Example usage:
  python speaker-splitter.py input.wav diarization.json
  
The script will:
1. Read the input WAV file and diarization JSON
2. Create separate WAV files for each speaker
3. Place files in a 'speaker_outputs' directory

Output files will be named:
- speaker_outputs/output-audio-speaker_00.wav
- speaker_outputs/output-audio-speaker_01.wav
etc.

JSON format should contain segments with:
- speaker: Speaker identifier
- start: Start time in format HH:MM:SS,MMM
- end: End time in format HH:MM:SS,MMM
        '''
    )
    
    # Add arguments
    parser.add_argument('audio_file', 
                      help='Input WAV audio file')
    parser.add_argument('json_file',
                      help='Input JSON file containing speaker diarization data')
    
    # Parse arguments
    args = parser.parse_args()
    
    # Process the audio
    process_audio(args.audio_file, args.json_file)
    print("\nProcess completed successfully!")

if __name__ == "__main__":
    print("Audio Speaker Separation Tool")
    print("----------------------------")
    main()