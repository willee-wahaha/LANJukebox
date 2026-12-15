import { apiRequest } from './client';

export const getUrl = () =>
  apiRequest<string>(`/url`);