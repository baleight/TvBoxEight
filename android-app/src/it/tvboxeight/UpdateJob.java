package it.tvboxeight;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import java.io.IOException;

/** Una volta al giorno, in Wi-Fi e a telefono fermo: aggiorna l'app da sola quando Android lo permette. */
public class UpdateJob extends JobService {
    private static final int ID = 1;

    static void schedule(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js.getPendingJob(ID) != null) return;
        js.schedule(new JobInfo.Builder(ID, new ComponentName(c, UpdateJob.class))
                .setPeriodic(24L * 3600 * 1000)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_UNMETERED)
                .setRequiresDeviceIdle(true)
                .setPersisted(true)
                .build());
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        if (!Updater.silent(this)) return false; // serve una conferma: ci pensa l'avviso nell'app
        new Thread(() -> {
            try {
                Release r = Updater.check(this);
                if (r != null && !MainActivity.visible) Updater.install(this, r);
            } catch (IOException | RuntimeException e) {
                // si riprova domani
            }
            jobFinished(params, false);
        }).start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return false;
    }
}
