import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext.jsx";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import MedicinesPage from "./pages/MedicinesPage.jsx";
import MedicineDetailPage from "./pages/MedicineDetailPage.jsx";
import DigitalPrescriptionPage from "./pages/DigitalPrescriptionPage.jsx";
import HandwrittenPrescriptionPage from "./pages/HandwrittenPrescriptionPage.jsx";
import MedicalReportsPage from "./pages/MedicalReportsPage.jsx";
import ProfilePage from "./pages/ProfilePage.jsx";
import PlannedModulePage from "./pages/PlannedModulePage.jsx";

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/medicines"
            element={
              <ProtectedRoute>
                <MedicinesPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/medicines/:id"
            element={
              <ProtectedRoute>
                <MedicineDetailPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/prescriptions"
            element={<Navigate to="/prescriptions/digital" replace />}
          />
          <Route
            path="/prescriptions/digital"
            element={
              <ProtectedRoute>
                <DigitalPrescriptionPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/prescriptions/handwritten"
            element={
              <ProtectedRoute>
                <HandwrittenPrescriptionPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/medical-reports"
            element={
              <ProtectedRoute>
                <MedicalReportsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/planned/medical-reports"
            element={<Navigate to="/medical-reports" replace />}
          />
          <Route
            path="/profile"
            element={
              <ProtectedRoute>
                <ProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/planned/:moduleKey"
            element={
              <ProtectedRoute>
                <PlannedModulePage />
              </ProtectedRoute>
            }
          />

          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
