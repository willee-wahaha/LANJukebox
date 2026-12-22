import { apiRequest } from './client';
import type { Album, Song } from '../types';

export const getAlbums = () => apiRequest<Album[]>('/albums', { method: 'GET' });

export const getAlbumSongs = (albumId: string) =>
  apiRequest<Song[]>(`/albums/${encodeURIComponent(albumId)}/songs`, { method: 'GET' });

export const refreshDatabase = () =>
  apiRequest<{ success: boolean }>('/albums/refresh', { method: 'POST' });