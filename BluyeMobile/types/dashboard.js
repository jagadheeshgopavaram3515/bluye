// Dashboard response shape reference for this JavaScript project.
// Keeping this in one place makes a future TypeScript migration straightforward.

/**
 * @typedef {Object} NavigationState
 * @property {string} status
 * @property {string} destination
 * @property {string} eta
 * @property {string} remaining
 * @property {string} current_segment
 * @property {number} progress
 */

/**
 * @typedef {Object} DashboardState
 * @property {'idle'|'listening'|'thinking'|'speaking'} state
 * @property {string} emotion
 * @property {string} assistant_text
 * @property {string} user_text
 * @property {boolean} nav_active
 * @property {NavigationState} navigation
 */

export {};
