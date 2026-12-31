import { apiRequest, jsonBody } from './client';
import type { PlayqueueResponse } from '../types';

export const getPlayqueue = () => apiRequest<PlayqueueResponse>('/playqueue');

export const addToPlayqueue = (songId: string) =>
  apiRequest<{ success: boolean }>('/playqueue', {
    method: 'POST',
    body: jsonBody({ song_id: songId }),
  });

export const playPlayqueue = () =>
  apiRequest<{ success: boolean }>('/playqueue/play', { method: 'POST' });

export const playPlayqueueFrom = (index: number) =>
  apiRequest<void>(`/playqueue/play/${index}`, { method: 'POST' });

export const removeFromPlayqueue = (index: number) =>
  apiRequest<void>(`/playqueue/${index}`, { method: 'DELETE' });

export const clearPlayqueue = () =>
  apiRequest<void>('/playqueue', { method: 'DELETE' });

export const reorderPlayqueue = (order: string[]) =>
  apiRequest<{ success: boolean }>('/playqueue/reorder', {
    method: 'PUT',
    body: jsonBody({ order }),
  });
