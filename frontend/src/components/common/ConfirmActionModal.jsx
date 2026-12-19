import React from 'react';
import { Modal } from './Modal';
import { Button } from './Button';

export const ConfirmActionModal = ({
  isOpen,
  onCancel,
  onConfirm,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'danger',
  loading = false,
  disabled = false,
  children
}) => (
  <Modal
    isOpen={isOpen}
    onClose={onCancel}
    title={title}
    subtitle={description}
    footer={(
      <>
        <Button type="button" variant="secondary" size="sm" onClick={onCancel} disabled={loading}>
          {cancelLabel}
        </Button>
        <Button type="button" variant={variant} size="sm" onClick={onConfirm} loading={loading} disabled={disabled}>
          {confirmLabel}
        </Button>
      </>
    )}
  >
    {children}
  </Modal>
);
