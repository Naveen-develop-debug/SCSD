/**
 * Smart Car Service Booking System
 * Subtask: SCSBS-13 - Client-side form validation for Login & Registration
 */

// 1. Validation rules matching the users database table schema
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_REGEX = /^[0-9]{10}$/; // 10-digit Sri Lankan phone number format (e.g., 0771234567)
const PASSWORD_REGEX = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$/; // Min 8 chars, 1 upper, 1 lower, 1 number

/**
 * Validate Registration Form
 * @param {Object} data - { full_name, email, phone, password, confirm_password }
 * @returns {Object} { isValid: boolean, errors: Object }
 */
function validateRegistrationForm(data) {
    const errors = {};

    // Full Name (Required, min 2 characters)
    if (!data.full_name || data.full_name.trim().length < 2) {
        errors.full_name = "Full name must be at least 2 characters long.";
    }

    // Email (Required, valid format)
    if (!data.email || !EMAIL_REGEX.test(data.email.trim())) {
        errors.email = "Please enter a valid email address.";
    }

    // Phone (Optional, but must be 10 digits if provided)
    if (data.phone && data.phone.trim() !== "" && !PHONE_REGEX.test(data.phone.trim())) {
        errors.phone = "Please enter a valid 10-digit phone number.";
    }

    // Password (Required, strong password)
    if (!data.password || !PASSWORD_REGEX.test(data.password)) {
        errors.password = "Password must be at least 8 characters and include uppercase, lowercase, and a number.";
    }

    // Confirm Password (Must match password)
    if (data.password !== data.confirm_password) {
        errors.confirm_password = "Passwords do not match.";
    }

    return {
        isValid: Object.keys(errors).length === 0,
        errors
    };
}

/**
 * Validate Login Form
 * @param {Object} data - { email, password }
 * @returns {Object} { isValid: boolean, errors: Object }
 */
function validateLoginForm(data) {
    const errors = {};

    if (!data.email || !EMAIL_REGEX.test(data.email.trim())) {
        errors.email = "Please enter a valid email address.";
    }

    if (!data.password || data.password.trim() === "") {
        errors.password = "Password is required.";
    }

    return {
        isValid: Object.keys(errors).length === 0,
        errors
    };
}

// Export for Node/React/ES Modules if needed
if (typeof module !== "undefined" && module.exports) {
    module.exports = { validateRegistrationForm, validateLoginForm };
}