import { DEMO_USER_ID } from './api';

const USER_ID_KEY = 'comunida_user_id';

export function getCurrentUserId() {
  return localStorage.getItem(USER_ID_KEY) || DEMO_USER_ID;
}

export function setCurrentUserId(userId) {
  if (userId) localStorage.setItem(USER_ID_KEY, userId);
}

export function clearCurrentUserId() {
  localStorage.removeItem(USER_ID_KEY);
  localStorage.removeItem('token');
}