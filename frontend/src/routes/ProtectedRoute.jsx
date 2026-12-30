import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { normalizeRole } from '../utils/rolePermissions';

export const ProtectedRoute = ({ children, allowedRoles }) => {
  const { isAuthenticated, user, canAccess, justLoggedOut } = useAuth();
  const location = useLocation();

  if (!isAuthenticated) {
    // Redirect to login preserving the attempted route only for deep-link visits,
    // never when the user explicitly signed out.
    return <Navigate to="/login" state={justLoggedOut ? null : { from: location }} replace />;
  }

  // Check specific allowed roles if specified on the route
  const normalizedRole = normalizeRole(user?.role);
  if (allowedRoles && allowedRoles.length > 0) {
    if (!allowedRoles.includes(normalizedRole)) {
      return <Navigate to="/unauthorized" state={{ attemptedPath: location.pathname }} replace />;
    }
  }

  // Check global capability matrix
  if (!canAccess(location.pathname)) {
    return <Navigate to="/unauthorized" state={{ attemptedPath: location.pathname }} replace />;
  }

  return children;
};
