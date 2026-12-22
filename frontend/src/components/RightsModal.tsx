import React, { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { Modal } from "./ui";

export const RightsModal: React.FC<{
  open: boolean;
  videoTitle: string;
  onClose: () => void;
  onConfirm: (basis: string, notes: string) => Promise<void>;
}> = ({ open, videoTitle, onClose, onConfirm }) => {
  const [basis, setBasis] = useState("owned");
  const [notes, setNotes] = useState("");
  const [checked, setChecked] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!checked) {
      setError("Please confirm you own or have explicit permission to process this video.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      await onConfirm(basis, notes);
      setChecked(false);
      setNotes("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save confirmation.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Copyright & Permissions Confirmation"
      subtitle={`Required before transcribing, clipping, or uploading "${videoTitle}"`}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="rounded-xl border border-hairline bg-elevated p-3.5 flex gap-3 text-xs text-muted leading-relaxed">
          <ShieldCheck className="h-5 w-5 text-accent shrink-0 mt-0.5" />
          <p>
            ViralClip AI only processes authorised footage. Do not upload or repurpose third-party
            YouTube videos without ownership, a license, or written creator permission.
          </p>
        </div>

        <div>
          <label className="label" htmlFor="rights-basis">
            Authorization Basis
          </label>
          <select
            id="rights-basis"
            value={basis}
            onChange={(e) => setBasis(e.target.value)}
            className="input"
          >
            <option value="owned">I own the original copyright to this video</option>
            <option value="explicit_permission">I have explicit written permission from the owner</option>
            <option value="creative_commons">Creative Commons (CC BY) with attribution</option>
            <option value="licensed">Licensed commercial stock / studio content</option>
          </select>
        </div>

        <div>
          <label className="label" htmlFor="rights-notes">
            Permission Reference or Attribution Note (Optional)
          </label>
          <textarea
            id="rights-notes"
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g., Original podcast recording, license ID, or creator permission email reference"
            className="input resize-none"
          />
        </div>

        <label className="flex items-start gap-2.5 text-xs text-ink cursor-pointer select-none">
          <input
            type="checkbox"
            checked={checked}
            onChange={(e) => setChecked(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-hairline accent-accent"
          />
          <span>
            I confirm that I own this video or hold explicit permission to extract clips, add captions,
            and publish derivative Shorts to my connected YouTube channel.
          </span>
        </label>

        {error && (
          <div className="rounded-xl border border-red-500/25 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-400">
            {error}
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="btn-secondary">
            Cancel
          </button>
          <button type="submit" disabled={loading || !checked} className="btn-primary">
            {loading ? "Saving..." : "Confirm Rights"}
          </button>
        </div>
      </form>
    </Modal>
  );
};
