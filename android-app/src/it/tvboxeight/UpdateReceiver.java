package it.tvboxeight;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.widget.Toast;

/** Esito dell'installazione; se Android vuole una conferma, apre la sua finestra. */
public class UpdateReceiver extends BroadcastReceiver {
    @Override
    @SuppressWarnings("deprecation")
    public void onReceive(Context c, Intent i) {
        int status = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent ask = i.getParcelableExtra(Intent.EXTRA_INTENT);
            // Con l'app chiusa niente finestre a sorpresa: l'aggiornamento si ripropone all'apertura.
            if (ask != null && MainActivity.visible) c.startActivity(ask.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (status != PackageInstaller.STATUS_SUCCESS && status != PackageInstaller.STATUS_FAILURE_ABORTED && MainActivity.visible) {
            Toast.makeText(c, "Aggiornamento non riuscito", Toast.LENGTH_LONG).show();
        }
    }
}
